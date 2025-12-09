# controllers/netcdf_controller.py
from flask import Blueprint, render_template, jsonify, abort
from models.netcdf_model import get_netcdf_file_metadata, load_grid_from_netcdf
from models.db import get_connection

bp = Blueprint('netcdf', __name__, url_prefix='/netcdf')


@bp.route('/<int:file_id>')
def view_netcdf(file_id: int):
    """
    카카오맵 + Canvas 오버레이 페이지
    """
    meta = get_netcdf_file_metadata(file_id)
    if not meta:
        abort(404, description="NetCDF 파일 메타데이터를 찾을 수 없습니다.")

    # 이미지 경로 가져오기
    conn = get_connection()
    try:
        cursor = conn.cursor(dictionary=True)
        cursor.execute(
            "SELECT image_path FROM netcdf_images WHERE file_id = %s LIMIT 1",
            (file_id,)
        )
        image_row = cursor.fetchone()
        cursor.close()

        # 이미지 경로를 meta에 추가
        if image_row and image_row['image_path']:
            image_path = image_row['image_path']
            # static/으로 시작하면 /를 앞에 붙임
            if image_path.startswith('static/'):
                meta['image_url'] = '/' + image_path
            else:
                meta['image_url'] = '/static/' + image_path
        else:
            meta['image_url'] = None

    finally:
        conn.close()

    # 메타데이터 출력 (터미널에서 확인 가능)
    print("=" * 80)
    print(f"📊 NetCDF 파일 메타데이터 (File ID: {file_id})")
    print("=" * 80)
    for key, value in meta.items():
        print(f"  {key:20s}: {value}")
    print("=" * 80)

    return render_template('netcdf_map.html', meta=meta)


@bp.route('/api/<int:file_id>/grid')
def api_netcdf_grid(file_id: int):
    """
    JS에서 사용: 그리드 데이터 + bounds 반환
    """
    meta = get_netcdf_file_metadata(file_id)
    if not meta:
        return jsonify({'error': 'file not found'}), 404

    filepath = meta['filepath']
    try:
        norm_grid, vmin, vmax = load_grid_from_netcdf(filepath)
    except Exception as e:
        return jsonify({'error': f'grid load failed: {e}'}), 500

    h, w = norm_grid.shape
    return jsonify({
        'file_id': meta['id'],
        'width': w,
        'height': h,
        'lat_min': float(meta['lat_min']) if meta['lat_min'] is not None else None,
        'lat_max': float(meta['lat_max']) if meta['lat_max'] is not None else None,
        'lon_min': float(meta['lon_min']) if meta['lon_min'] is not None else None,
        'lon_max': float(meta['lon_max']) if meta['lon_max'] is not None else None,
        'vmin': vmin,
        'vmax': vmax,
        # 실제 서비스에서는 데이터량 때문에 downsample 또는 타일링을 고려하는 게 좋음
        'values': norm_grid.tolist()
    })


@bp.route('/api/<int:file_id>/value')
def api_get_value_at_coordinate(file_id: int):
    """
    특정 위경도 좌표의 데이터 값을 반환하는 API
    Query Parameters:
        - lat: 위도
        - lng: 경도
    """
    from flask import request

    lat = request.args.get('lat', type=float)
    lng = request.args.get('lng', type=float)

    if lat is None or lng is None:
        return jsonify({'error': 'lat, lng 파라미터가 필요합니다.'}), 400

    meta = get_netcdf_file_metadata(file_id)
    if not meta:
        return jsonify({'error': 'file not found'}), 404

    # 좌표 범위 확인
    if (meta['lat_min'] is None or meta['lat_max'] is None or
        meta['lon_min'] is None or meta['lon_max'] is None):
        return jsonify({'error': '파일의 좌표 정보가 없습니다.'}), 500

    if not (meta['lat_min'] <= lat <= meta['lat_max'] and
            meta['lon_min'] <= lng <= meta['lon_max']):
        return jsonify({'error': '좌표가 데이터 범위를 벗어났습니다.'}), 400

    # NetCDF 파일에서 데이터 로드
    filepath = meta['filepath']
    try:
        norm_grid, vmin, vmax = load_grid_from_netcdf(filepath)
    except Exception as e:
        return jsonify({'error': f'데이터 로드 실패: {e}'}), 500

    h, w = norm_grid.shape

    # 위경도를 이미지 픽셀 좌표로 변환
    # lat, lng을 이미지 내부 비율로 변환
    u = (lng - meta['lon_min']) / (meta['lon_max'] - meta['lon_min'])  # 0~1
    v = (meta['lat_max'] - lat) / (meta['lat_max'] - meta['lat_min'])  # 0~1 (위가 0)

    img_x = int(u * w)
    img_y = int(v * h)

    # 경계 체크
    img_x = max(0, min(img_x, w - 1))
    img_y = max(0, min(img_y, h - 1))

    # 정규화된 값 가져오기
    normalized_value = float(norm_grid[img_y, img_x])

    # 실제 값으로 역변환
    actual_value = vmin + normalized_value * (vmax - vmin)

    return jsonify({
        'lat': lat,
        'lng': lng,
        'pixel_x': img_x,
        'pixel_y': img_y,
        'normalized_value': normalized_value,
        'actual_value': actual_value,
        'value_min': vmin,
        'value_max': vmax,
        'filename': meta['filename'],
        'variable_id': meta['variable_id'],
        'observation_datetime': str(meta['observation_datetime']) if meta['observation_datetime'] else None
    })
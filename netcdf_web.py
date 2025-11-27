#!/usr/bin/env python3
"""
NetCDF 파일 웹 인터페이스
Flask를 사용하여 브라우저에서 파일을 처리할 수 있습니다.
"""

from flask import Flask, render_template, request, jsonify, redirect, url_for, flash, send_from_directory
from pathlib import Path
import mysql.connector
from mysql.connector import Error
from netcdf_database import process_directory, connect_database, scan_directory
from config import DB_CONFIG, BASE_DIRECTORY, IMAGE_DPI
import logging
from datetime import datetime
from PIL import Image
import json

try:
  from pyproj import CRS, Transformer  # type: ignore
  PYPROJ_AVAILABLE = True
except ImportError:
  PYPROJ_AVAILABLE = False

# Flask 앱 초기화
app = Flask(__name__)
app.secret_key = 'netcdf-secret-key-2025'  # 실제 운영 환경에서는 환경 변수 사용 권장

# 로깅 설정
logging.basicConfig(
  level=logging.INFO,
  format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


@app.route('/')
def index():
  """메인 페이지"""
  return render_template('index.html')


@app.route('/list')
def file_list():
  """파일 목록 페이지"""
  return render_template('file_list.html')


@app.route('/map')
def map_only():
  """카카오맵만 보여주는 페이지"""
  return render_template('map.html')


@app.route('/process', methods=['POST'])
def process_files():
  """파일 처리 API"""
  try:
    directory = request.form.get('directory', BASE_DIRECTORY)
    
    if not directory:
      return jsonify({
        'success': False,
        'message': '디렉토리를 지정해주세요'
      }), 400
    
    # 디렉토리 존재 확인
    if not Path(directory).exists():
      return jsonify({
        'success': False,
        'message': f'디렉토리가 존재하지 않습니다: {directory}'
      }), 400
    
    # 파일 처리
    results = process_directory(directory)
    
    return jsonify({
      'success': True,
      'message': '처리가 완료되었습니다',
      'results': results
    })
    
  except Exception as e:
    logger.error(f"파일 처리 중 오류 발생: {e}")
    return jsonify({
      'success': False,
      'message': str(e)
    }), 500


@app.route('/api/scan', methods=['POST'])
def scan_files():
  """디렉토리 스캔 API (데이터베이스 삽입 없이)"""
  try:
    directory = request.json.get('directory', BASE_DIRECTORY)
    
    if not directory:
      return jsonify({
        'success': False,
        'message': '디렉토리를 지정해주세요'
      }), 400
    
    # 디렉토리 존재 확인
    if not Path(directory).exists():
      return jsonify({
        'success': False,
        'message': f'디렉토리가 존재하지 않습니다: {directory}'
      }), 400
    
    # 파일 스캔
    nc_files = scan_directory(directory)
    
    # 데이터베이스에서 존재하는 파일 확인
    existing_files = set()
    try:
      connection = connect_database()
      cursor = connection.cursor()
      
      for filepath in nc_files:
        cursor.execute(
          "SELECT COUNT(*) FROM netcdf_files WHERE filepath = %s",
          (filepath,)
        )
        if cursor.fetchone()[0] > 0:
          existing_files.add(filepath)
      
      cursor.close()
      connection.close()
      
    except Exception as e:
      logger.warning(f"데이터베이스 확인 중 오류: {e}")
    
    new_files = [f for f in nc_files if f not in existing_files]
    
    return jsonify({
      'success': True,
      'total': len(nc_files),
      'new': len(new_files),
      'existing': len(existing_files),
      'files': nc_files[:100],  # 최대 100개만 반환
      'new_files': new_files[:100]
    })
    
  except Exception as e:
    logger.error(f"파일 스캔 중 오류 발생: {e}")
    return jsonify({
      'success': False,
      'message': str(e)
    }), 500


@app.route('/api/status')
def get_status():
  """데이터베이스 상태 확인"""
  try:
    connection = connect_database()
    cursor = connection.cursor()
    
    # 총 파일 수
    cursor.execute("SELECT COUNT(*) FROM netcdf_files")
    total_files = cursor.fetchone()[0]
    
    # 최근 추가된 파일
    cursor.execute(
      "SELECT filename, observation_datetime, created_at "
      "FROM netcdf_files ORDER BY created_at DESC LIMIT 10"
    )
    recent_files = cursor.fetchall()
    
    # 통계
    cursor.execute("SELECT COUNT(DISTINCT satellite) FROM netcdf_files")
    satellite_count = cursor.fetchone()[0]
    
    cursor.execute("SELECT COUNT(DISTINCT variable_id) FROM netcdf_files")
    variable_count = cursor.fetchone()[0]
    
    cursor.close()
    connection.close()
    
    return jsonify({
      'success': True,
      'total_files': total_files,
      'satellite_count': satellite_count,
      'variable_count': variable_count,
      'recent_files': [
        {
          'filename': row[0],
          'observation_datetime': row[1],
          'created_at': row[2]
        }
        for row in recent_files
      ]
    })
    
  except Exception as e:
    logger.error(f"상태 조회 중 오류 발생: {e}")
    return jsonify({
      'success': False,
      'message': str(e)
    }), 500


@app.route('/api/files')
def get_files():
  """파일 목록 API"""
  try:
    connection = connect_database()
    cursor = connection.cursor()
    
    query = """
      SELECT 
        f.id, f.filename, f.satellite, f.observation_datetime, 
        f.file_size, f.variable_count, f.has_preview, f.preview_count,
        f.created_at,
        (
          SELECT image_path 
          FROM netcdf_images 
          WHERE file_id = f.id 
          ORDER BY created_at DESC, id DESC 
          LIMIT 1
        ) AS preview_image_path
      FROM netcdf_files f
      ORDER BY f.observation_datetime DESC, f.created_at DESC
      LIMIT 1000
    """
    
    cursor.execute(query)
    files = [
      {
        'id': row[0],
        'filename': row[1],
        'satellite': row[2],
        'observation_datetime': row[3],
        'file_size': row[4],
        'variable_count': row[5],
        'has_preview': row[6],
        'preview_count': row[7],
        'created_at': row[8],
        'preview_image_url': (
          ('/static/' + row[9]) if row[9] and row[9].startswith('generated_images')
          else ('/' + row[9]) if row[9] and row[9].startswith('static/generated_images')
          else row[9] if row[9] and row[9].startswith('/')
          else ('/' + row[9]) if row[9]
          else None
        )
      }
      for row in cursor.fetchall()
    ]
    
    cursor.close()
    connection.close()
    
    return jsonify({
      'success': True,
      'files': files,
      'count': len(files)
    })
    
  except Exception as e:
    logger.error(f"파일 목록 조회 중 오류 발생: {e}")
    return jsonify({
      'success': False,
      'message': str(e)
    }), 500


@app.route('/api/image/<int:file_id>')
def get_image_info(file_id):
  """파일 이미지 정보 API"""
  try:
    connection = connect_database()
    cursor = connection.cursor()
    
    query = """
      SELECT 
        i.id, i.image_path, i.variable_name, i.width, i.height,
        f.filename, f.observation_datetime, f.filepath, i.description,
        f.id as file_id, f.global_attributes
      FROM netcdf_images i
      JOIN netcdf_files f ON i.file_id = f.id
      WHERE f.id = %s
      LIMIT 1
    """
    
    cursor.execute(query, (file_id,))
    result = cursor.fetchone()
    
    cursor.close()
    connection.close()
    
    if result:
      # 이미지 경로를 static URL로 변환
      image_path = result[1]
      if image_path.startswith('generated_images'):
        # old path: generated_images/123/file.png
        image_url = '/static/' + image_path
      elif image_path.startswith('static/generated_images'):
        # already correct
        image_url = '/' + image_path
      else:
        # already has /
        image_url = image_path if image_path.startswith('/') else '/' + image_path
      
      # GeoJSON 파싱 (description에서)
      coordinates = None
      description_value = result[8] if len(result) > 8 else None
      filepath = result[7]  # 파일 경로 (나중에 fallback으로 사용)
      associated_file_id = result[9] if len(result) > 9 else None
      global_attributes_value = result[10] if len(result) > 10 else None
      
      logger.info(f"이미지 조회 - file_id: {file_id}")
      logger.info(f"  description 길이: {len(description_value) if description_value else 0}")
      logger.info(f"  description 내용 (처음 200자): {description_value[:200] if description_value else 'None'}")
      logger.info(f"  filepath: {filepath}")
      
      # 이미지 DPI 추출
      dpi_x = None
      dpi_y = None
      try:
        image_file_path = Path(__file__).resolve().parent / image_path.lstrip('/')
        with Image.open(image_file_path) as pil_img:
          dpi_info = pil_img.info.get('dpi')
          if isinstance(dpi_info, tuple) and len(dpi_info) >= 2:
            dpi_x = float(dpi_info[0])
            dpi_y = float(dpi_info[1])
          elif isinstance(dpi_info, (int, float)):
            dpi_x = dpi_y = float(dpi_info)
      except FileNotFoundError:
        logger.warning(f"⚠️ DPI 추출용 이미지 파일을 찾을 수 없습니다: {image_path}")
      except Exception as dpi_error:
        logger.warning(f"⚠️ DPI 추출 실패: {dpi_error}")
      
      if dpi_x is None or dpi_y is None:
        dpi_x = dpi_x if dpi_x is not None else float(IMAGE_DPI)
        dpi_y = dpi_y if dpi_y is not None else float(IMAGE_DPI)
      
      try:
        if description_value and description_value.strip():
          description_str = description_value.strip()
          
          if description_str.startswith('{') or description_str.startswith('['):
            logger.info(f"GeoJSON 파싱 시도 - description 시작: {description_str[:100]}")
            geojson_data = json.loads(description_str)
            logger.info(f"GeoJSON 파싱 성공 - 타입: {geojson_data.get('type', 'unknown')}, keys: {list(geojson_data.keys())}")
            
            if 'geometry' in geojson_data and 'coordinates' in geojson_data['geometry']:
              geometry = geojson_data['geometry']
              geometry_type = geometry.get('type', '')
              
              if geometry_type == 'Polygon':
                coords = geometry['coordinates'][0]  # 외부 링
                logger.info(f"Polygon 좌표 데이터 발견 - 좌표 개수: {len(coords)}")
                
                lons = [coord[0] for coord in coords]
                lats = [coord[1] for coord in coords]
                min_lat = min(lats)
                max_lat = max(lats)
                min_lng = min(lons)
                max_lng = max(lons)
                corner_points = [
                  {'name': 'SW', 'lat': float(lats[0]), 'lng': float(lons[0])},
                  {'name': 'NW', 'lat': float(lats[1]), 'lng': float(lons[1])},
                  {'name': 'NE', 'lat': float(lats[2]), 'lng': float(lons[2])},
                  {'name': 'SE', 'lat': float(lats[3]), 'lng': float(lons[3])}
                ]
                coordinates = {
                  'bounds': {
                    'sw': {'lat': float(min_lat), 'lng': float(min_lng)},
                    'ne': {'lat': float(max_lat), 'lng': float(max_lng)}
                  },
                  'center': {
                    'lat': float((min_lat + max_lat) / 2),
                    'lng': float((min_lng + max_lng) / 2)
                  },
                  'corner_points': corner_points
                }
                logger.info(f"✅ 좌표 정보 생성 완료: {coordinates}")
              elif geometry_type == 'Point' or 'features' in geojson_data:
                if 'features' in geojson_data:
                  features = geojson_data['features']
                  if features:
                    all_lons = []
                    all_lats = []
                    for feature in features:
                      if 'geometry' in feature and 'coordinates' in feature['geometry']:
                        coords = feature['geometry']['coordinates']
                        if len(coords) >= 2:
                          all_lons.append(coords[0])
                          all_lats.append(coords[1])
                    
                    if all_lons and all_lats:
                      min_lat = min(all_lats)
                      max_lat = max(all_lats)
                      min_lng = min(all_lons)
                      max_lng = max(all_lons)
                      coordinates = {
                        'bounds': {
                          'sw': {'lat': float(min_lat), 'lng': float(min_lng)},
                          'ne': {'lat': float(max_lat), 'lng': float(max_lng)}
                        },
                        'center': {
                          'lat': float((min_lat + max_lat) / 2),
                          'lng': float((min_lng + max_lng) / 2)
                        }
                      }
                      logger.info(f"✅ FeatureCollection에서 좌표 정보 생성 완료: {coordinates}")
            elif 'properties' in geojson_data and 'bounds' in geojson_data['properties']:
              props = geojson_data['properties']
              coordinates = {
                'bounds': props['bounds'],
                'center': props.get('center', {
                  'lat': (props['bounds']['sw']['lat'] + props['bounds']['ne']['lat']) / 2,
                  'lng': (props['bounds']['sw']['lng'] + props['bounds']['ne']['lng']) / 2
                }),
                'corner_points': props.get('corner_points')
              }
              logger.info(f"✅ properties에서 좌표 정보 추출 완료: {coordinates}")
      except json.JSONDecodeError as e:
        logger.warning(f"⚠️ GeoJSON 파싱 실패 (JSON 오류): {e}")
        logger.warning(f"  description 내용: {description_value[:200] if description_value else None}")
        coordinates = None
      except Exception as e:
        logger.error(f"❌ 좌표 정보 추출 중 오류: {e}, 오류 타입: {type(e).__name__}")
        import traceback
        logger.error(f"  오류 스택: {traceback.format_exc()}")
        coordinates = None
      
      def compute_coordinates_from_global_attrs(global_attrs):
        if not PYPROJ_AVAILABLE or not global_attrs or not str(global_attrs).strip():
          return None
        try:
          attrs = global_attrs if isinstance(global_attrs, dict) else json.loads(global_attrs)
          required_fields = [
            'standard_parallel1', 'standard_parallel2',
            'origin_latitude', 'central_meridian',
            'upper_left_easting', 'upper_left_northing',
            'upper_right_easting', 'upper_right_northing',
            'lower_left_easting', 'lower_left_northing',
            'lower_right_easting', 'lower_right_northing'
          ]
          if not all(field in attrs for field in required_fields):
            return None
          
          lat_1 = float(attrs['standard_parallel1'])
          lat_2 = float(attrs['standard_parallel2'])
          lat_0 = float(attrs['origin_latitude'])
          lon_0 = float(attrs['central_meridian'])
          x_0 = float(attrs.get('false_easting', 0.0))
          y_0 = float(attrs.get('false_northing', 0.0))
          ellipsoid = attrs.get('ellipsoid_name', 'GRS80')
          
          lcc_crs = CRS.from_dict({
            'proj': 'lcc',
            'lat_1': lat_1,
            'lat_2': lat_2,
            'lat_0': lat_0,
            'lon_0': lon_0,
            'x_0': x_0,
            'y_0': y_0,
            'units': 'm',
            'ellps': ellipsoid.lower() if isinstance(ellipsoid, str) else 'GRS80'
          })
          transformer = Transformer.from_crs(lcc_crs, CRS.from_epsg(4326), always_xy=True)
          
          corners = {
            'NW': (float(attrs['upper_left_easting']), float(attrs['upper_left_northing'])),
            'NE': (float(attrs['upper_right_easting']), float(attrs['upper_right_northing'])),
            'SW': (float(attrs['lower_left_easting']), float(attrs['lower_left_northing'])),
            'SE': (float(attrs['lower_right_easting']), float(attrs['lower_right_northing']))
          }
          
          corner_points = []
          lats = []
          lngs = []
          for name, (x_val, y_val) in corners.items():
            lon, lat = transformer.transform(x_val, y_val)
            corner_points.append({'name': name, 'lat': float(lat), 'lng': float(lon)})
            lats.append(lat)
            lngs.append(lon)
          
          bounds = {
            'sw': {'lat': float(min(lats)), 'lng': float(min(lngs))},
            'ne': {'lat': float(max(lats)), 'lng': float(max(lngs))}
          }
          center = {
            'lat': float(sum(lats) / len(lats)),
            'lng': float(sum(lngs) / len(lngs))
          }
          
          return {
            'bounds': bounds,
            'center': center,
            'corner_points': corner_points
          }
        except Exception as transform_error:
          logger.warning(f"⚠️ 글로벌 속성 기반 좌표 변환 실패: {transform_error}")
          return None
      
      # 좌표가 없고 파일이 존재하면 직접 추출 시도 (fallback)
      if not coordinates and filepath:
        logger.info(f"🔍 좌표 정보가 없어서 NetCDF 파일에서 직접 추출 시도: {filepath}")
        try:
          from netcdf_database import extract_geojson_from_netcdf
          import os
          
          if os.path.exists(filepath):
            logger.info(f"✅ 파일 존재 확인: {filepath}")
            geojson_data = extract_geojson_from_netcdf(filepath)
            
            if geojson_data:
              logger.info(f"✅ NetCDF에서 직접 추출한 GeoJSON: {geojson_data.get('type', 'unknown')}")
              
              # properties에서 bounds 추출
              if 'properties' in geojson_data and 'bounds' in geojson_data['properties']:
                props = geojson_data['properties']
                coordinates = {
                  'bounds': props['bounds'],
                  'center': props.get('center', {
                    'lat': (props['bounds']['sw']['lat'] + props['bounds']['ne']['lat']) / 2,
                    'lng': (props['bounds']['sw']['lng'] + props['bounds']['ne']['lng']) / 2
                  })
                }
                logger.info(f"✅ NetCDF에서 직접 추출한 좌표 정보: {coordinates}")
                
                # 추출한 좌표를 데이터베이스에 저장 (다음번에는 빠르게 로드)
                try:
                  connection_for_update = connect_database()
                  cursor_for_update = connection_for_update.cursor()
                  geojson_str = json.dumps(geojson_data, ensure_ascii=False)
                  geojson_to_save = geojson_str[:10000] if len(geojson_str) > 10000 else geojson_str
                  cursor_for_update.execute(
                    "UPDATE netcdf_images SET description = %s WHERE file_id = %s",
                    (geojson_to_save, file_id)
                  )
                  connection_for_update.commit()
                  cursor_for_update.close()
                  connection_for_update.close()
                  logger.info(f"✅ 추출한 좌표 정보를 데이터베이스에 저장 완료")
                except Exception as e:
                  logger.warning(f"⚠️ 추출한 좌표 정보 저장 실패: {e}")
              else:
                logger.warning(f"⚠️ 추출한 GeoJSON에 bounds가 없음: {list(geojson_data.keys())}")
            else:
              logger.warning(f"⚠️ extract_geojson_from_netcdf가 None을 반환했습니다")
          else:
            logger.warning(f"⚠️ 파일이 존재하지 않음: {filepath}")
        except Exception as e:
          logger.error(f"❌ NetCDF에서 직접 추출 실패: {e}")
          import traceback
          logger.error(f"  오류 스택: {traceback.format_exc()}")
      
      if not coordinates:
        if global_attributes_value:
          coordinates = compute_coordinates_from_global_attrs(global_attributes_value)
          if coordinates:
            logger.info("✅ 글로벌 속성에서 좌표 정보 계산 완료")
      
      if not coordinates:
        logger.warning(f"⚠️ 최종적으로 좌표 정보를 찾을 수 없음 - file_id: {file_id}")
      
      return jsonify({
        'success': True,
        'image': {
          'id': result[0],
          'image_path': result[1],
          'image_url': image_url,
          'variable_name': result[2],
          'width': result[3],
          'height': result[4],
          'filename': result[5],
          'observation_datetime': result[6],
          'filepath': result[7],
          'coordinates': coordinates,
          'file_id': associated_file_id,
          'global_attributes': (
            json.loads(global_attributes_value)
            if global_attributes_value and str(global_attributes_value).strip().startswith(('{', '['))
            else global_attributes_value
          ),
          'dpi': {
            'x': dpi_x,
            'y': dpi_y
          }
        }
      })
    else:
      return jsonify({
        'success': False,
        'message': '이미지를 찾을 수 없습니다'
      }), 404
      
  except Exception as e:
    logger.error(f"이미지 조회 중 오류 발생: {e}")
    return jsonify({
      'success': False,
      'message': str(e)
    }), 500


@app.route('/static/generated_images/<path:filename>')
def serve_image(filename):
  """이미지 파일 제공"""
  return send_from_directory('static/generated_images', filename)


@app.route('/api/search', methods=['POST'])
def search_files():
  """파일 검색 API"""
  try:
    data = request.json
    query = data.get('query', '')
    limit = data.get('limit', 100)
    
    connection = connect_database()
    cursor = connection.cursor()
    
    search_query = """
      SELECT id, filename, satellite, observation_datetime, created_at
      FROM netcdf_files
      WHERE filename LIKE %s OR satellite LIKE %s
      ORDER BY observation_datetime DESC
      LIMIT %s
    """
    
    search_pattern = f'%{query}%'
    cursor.execute(search_query, (search_pattern, search_pattern, limit))
    
    files = [
      {
        'id': row[0],
        'filename': row[1],
        'satellite': row[2],
        'observation_datetime': row[3],
        'created_at': row[4]
      }
      for row in cursor.fetchall()
    ]
    
    cursor.close()
    connection.close()
    
    return jsonify({
      'success': True,
      'files': files,
      'count': len(files)
    })
    
  except Exception as e:
    logger.error(f"검색 중 오류 발생: {e}")
    return jsonify({
      'success': False,
      'message': str(e)
    }), 500


if __name__ == "__main__":
  app.run(debug=True, host='0.0.0.0', port=5001)


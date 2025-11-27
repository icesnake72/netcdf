import os
from io import BytesIO


from flask import Flask, request, redirect, url_for, render_template_string, jsonify, send_from_directory
from netCDF4 import Dataset
import numpy as np
from PIL import Image
from pyproj import CRS, Transformer

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import cartopy.crs as ccrs
import cartopy.feature as cfeature

import geopandas as gpd
from shapely.geometry import Point

ADMIN_GDF = None

app = Flask(__name__)
os.makedirs("static", exist_ok=True)

# 전역 변수 (데모용 – 실제 서비스에서는 세션/캐시 등으로 관리 권장)
CURRENT_DATA = {
    "data": None,      # 2D numpy array (픽셀 값)
    "lat": None,       # 2D numpy array (위도)
    "lon": None,       # 2D numpy array (경도)
    "height": None,    # 이미지 높이 (픽셀)
    "width": None,     # 이미지 너비 (픽셀)
    "image_path": None, # 생성된 PNG 경로
    "coast_path": None   # 해안선 이미지 경로
}

# 간단한 HTML 템플릿 (Flask 템플릿 대신 문자열로 처리)
HTML_TEMPLATE = r"""
<!doctype html>
<html lang="ko">
<head>
    <meta charset="utf-8">
    <title>NetCDF 위성 이미지 뷰어</title>
    <style>
        body {
            font-family: system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
            margin: 20px;
        }
        .image-wrapper {
            position: relative;
            display: inline-block;
        }
        #sat-image {
            position: relative;
            z-index: 1;
        }
        #coast-overlay {
            position: absolute;
            top: 0;
            left: 0;
            z-index: 2;
            pointer-events: none; /* 마우스 이벤트는 아래 위성 이미지가 받도록 */
        }
        .container {
            display: flex;
            gap: 20px;
        }
        .left, .right {
            border: 1px solid #ccc;
            padding: 16px;
            border-radius: 8px;
        }
        img#sat-image {
            border: 1px solid #333;
            image-rendering: pixelated;
            image-rendering: crisp-edges;
            max-width: none;  /* 축소 방지 */
            max-height: none; /* 축소 방지 */
            display: block;
        }
        .info-row {
            margin-bottom: 8px;
        }
        code {
            background: #f5f5f5;
            padding: 2px 4px;
            border-radius: 3px;
        }
        .small {
            font-size: 12px;
            color: #666;
        }
    </style>
</head>
<body>
    <h1>NetCDF 위성 이미지 뷰어 (1:1 픽셀 & 좌표 조회)</h1>

    <form action="{{ url_for('upload') }}" method="post" enctype="multipart/form-data">
        <div>
            <label for="file">NetCDF 파일 선택 (.nc)</label>
            <input type="file" name="file" id="file" required>
            <button type="submit">업로드 & 표시</button>
        </div>
        <div class="small">
            * 데모 코드는 2차원 변수 <code>image_pixel_values</code>가 있다고 가정합니다.<br>
            * GK-2A LCC 메타데이터(projection_type, standard_parallel1/2, origin_latitude, central_meridian, pixel_size, upper_left_*, …)를 사용합니다.
        </div>
    </form>

    {% if image_url %}
    <hr>
    <div class="container">
        <div class="left">
            <h2>이미지 (1:1 픽셀)</h2>
            <p class="small">
                이미지는 원본 크기 {{ width }} × {{ height }} 픽셀로 표시됩니다.<br>
                이미지를 클릭하면 해당 픽셀의 좌표/위경도/값이 오른쪽에 표시됩니다.
            </p>
            <div class="image-wrapper">
                <img id="sat-image" src="{{ image_url }}" width="{{ width }}" height="{{ height }}">
                {% if coast_url %}
                <img id="coast-overlay" src="{{ coast_url }}" width="{{ width }}" height="{{ height }}">
                {% endif %}
            </div>
        </div>

        <div class="right">
            <h2>선택한 픽셀 정보</h2>
            <div class="info-row">픽셀 좌표: <code id="px-coord">-</code></div>
            <div class="info-row">위도(lat): <code id="lat">-</code></div>
            <div class="info-row">경도(lon): <code id="lon">-</code></div>
            <div class="info-row">값(value): <code id="value">-</code></div>
            <div class="info-row">지역(region): <code id="region">-</code></div>
        </div>
    </div>
    {% endif %}

    <script>
    (function() {
        const img = document.getElementById("sat-image");
        if (!img) return;

        img.addEventListener("click", function(ev) {
            // 이미지 내에서의 클릭 위치 (디스플레이 좌표)
            const rect = img.getBoundingClientRect();
            const x = ev.clientX - rect.left;
            const y = ev.clientY - rect.top;

            // 만약 CSS scaling이 생길 경우를 대비해서 계산
            const scaleX = img.naturalWidth / img.clientWidth;
            const scaleY = img.naturalHeight / img.clientHeight;

            const px = Math.floor(x * scaleX);
            const py = Math.floor(y * scaleY);

            fetch(`/info?x=${px}&y=${py}`)
                .then(resp => resp.json())
                .then(data => {
                    document.getElementById("px-coord").textContent = `(${data.x}, ${data.y})`;
                    document.getElementById("lat").textContent      = data.lat !== null ? data.lat.toFixed(6) : "N/A";
                    document.getElementById("lon").textContent      = data.lon !== null ? data.lon.toFixed(6) : "N/A";
                    document.getElementById("value").textContent    = data.value !== null ? data.value : "N/A";
                    document.getElementById("region").textContent = data.region ? data.region.name : "N/A";
                })
                .catch(err => {
                    console.error(err);
                    alert("정보를 가져오는 중 오류가 발생했습니다.");
                });
        });
    })();
    </script>
</body>
</html>
"""

def load_admin_regions():
    global ADMIN_GDF
    print("→ 한국 행정구역 GeoJSON 로딩중...")

    ADMIN_GDF = gpd.read_file("skorea_geo.json")  # 파일명에 맞게 적기
    ADMIN_GDF = ADMIN_GDF.to_crs(epsg=4326)      # 혹시 몰라서 위경도 명시

    # 속성 컬럼 이름 확인 (너 파일 형식 기준)
    # properties: code, name, name_eng, base_year
    print("로딩된 지역 수:", len(ADMIN_GDF))

def find_region(lat, lon):
    """특정 위경도 좌표가 속한 시군구 이름 반환"""
    if ADMIN_GDF is None:
        return None

    pt = Point(lon, lat)

    # 폴리곤 내부 여부 검사
    match = ADMIN_GDF[ADMIN_GDF.contains(pt)]

    if len(match) == 0:
        return None

    row = match.iloc[0]
    return {
        "code": row["code"],
        "name": row["name"],
        "name_eng": row["name_eng"],
        "base_year": row["base_year"]
    }


def generate_coastline_overlay(attrs, width, height, output_path):
    """
    위성 파일과 동일한 Lambert Conformal Conic(LCC) 투영을 사용하여
    정확히 일치하는 coastline PNG 생성.
    """

    # 1) 위성의 LCC 파라미터 읽기
    lat_1 = float(attrs["standard_parallel1"])
    lat_2 = float(attrs["standard_parallel2"])
    lat_0 = float(attrs["origin_latitude"])
    lon_0 = float(attrs["central_meridian"])

    x_0 = float(attrs.get("false_easting", 0.0))
    y_0 = float(attrs.get("false_northing", 0.0))

    pixel_size = float(attrs["pixel_size"])

    # 영역 좌표(easting/northing)
    ulx = float(attrs["upper_left_easting"])
    uly = float(attrs["upper_left_northing"])
    lrx = float(attrs["lower_right_easting"])
    lry = float(attrs["lower_right_northing"])

    # 2) 위성과 동일 projection 생성
    proj = ccrs.LambertConformal(
        central_longitude=lon_0,
        central_latitude=lat_0,
        standard_parallels=(lat_1, lat_2),
        false_easting=x_0,
        false_northing=y_0
    )
    

    # 3) PNG 크기 = 위성 이미지 크기
    dpi = 100
    figsize = (width / dpi, height / dpi)

    fig = plt.figure(figsize=figsize, dpi=dpi)
    ax = plt.axes(projection=proj)

    # 4) extent를 easting/northing으로 설정해야 함 ← 가장 중요!
    ax.set_extent([ulx, lrx, lry, uly], crs=proj)

    # 5) 지도 라인 그리기
    ax.coastlines(resolution="10m", linewidth=0.8)
    ax.add_feature(cfeature.BORDERS, linewidth=0.4)

    # 투명 배경 만들기
    ax.set_axis_off()
    fig.patch.set_alpha(0)
    plt.subplots_adjust(0, 0, 1, 1)

    fig.savefig(output_path, transparent=True, dpi=dpi)
    plt.close(fig)
    

def load_netcdf_and_prepare(file_path: str):
    """
    NetCDF 파일을 열어서:
    - data (image_pixel_values)
    - lat/lon 2D 배열 (없으면 LCC 메타데이터로 계산)
    - PNG 이미지 생성
    을 수행하고 CURRENT_DATA에 저장.
    """

    ds = Dataset(file_path, "r")

    # 1) 과학 변수 선택 (여기선 image_pixel_values를 가정)
    if "image_pixel_values" in ds.variables:
        var = ds.variables["image_pixel_values"]
    else:
        # 2차원 변수 중 첫 번째를 사용 (fallback)
        two_d_vars = [
            v for v in ds.variables.values()
            if len(v.dimensions) == 2
        ]
        if not two_d_vars:
            raise RuntimeError("2차원 이미지 변수(image_pixel_values 등)를 찾을 수 없습니다.")
        var = two_d_vars[0]

    data = np.array(var[:], dtype=np.float64)  # (ny, nx)
    ny, nx = data.shape

    # 2) lat/lon 변수 있으면 사용
    if "lat" in ds.variables and "lon" in ds.variables:
        lat = np.array(ds.variables["lat"][:], dtype=np.float64)
        lon = np.array(ds.variables["lon"][:], dtype=np.float64)
        if lat.shape != data.shape or lon.shape != data.shape:
            raise RuntimeError("lat/lon 배열의 shape이 데이터와 다릅니다.")
    else:
        # 3) Lambert Conformal Conic 메타데이터를 이용해 lat/lon 계산
        attrs = ds.__dict__

        proj_type = attrs.get("projection_type", "").lower()
        if "lambert" not in proj_type:
            raise RuntimeError("projection_type이 lambert_conformal_conic이 아니거나 알 수 없습니다.")

        lat_1 = float(attrs["standard_parallel1"])
        lat_2 = float(attrs["standard_parallel2"])
        lat_0 = float(attrs["origin_latitude"])
        lon_0 = float(attrs["central_meridian"])

        x_0 = float(attrs.get("false_easting", 0.0))
        y_0 = float(attrs.get("false_northing", 0.0))

        pixel_size = float(attrs["pixel_size"])

        upper_left_e = float(attrs["upper_left_easting"])
        upper_left_n = float(attrs["upper_left_northing"])

        # LCC 좌표계 정의
        crs_lcc = CRS.from_proj4(
          f"+proj=lcc "
          f"+lat_1={lat_1} +lat_2={lat_2} "
          f"+lat_0={lat_0} +lon_0={lon_0} "
          f"+x_0={x_0} +y_0={y_0} "
          f"+units=m +ellps=WGS84 +no_defs"
        )
        # crs_lcc = CRS.from_proj4(
        #     f"+proj=lcc +lat_1={lat_1} +lat_2={lat_2} "
        #     f"+lat_0={lat_0} +lon_0={lon_0} "
        #     f"+x_0={x_0} +y_0={y_0} +units=m +no_defs"
        # )
        crs_geo = CRS.from_epsg(4326)  # WGS84 lat/lon

        transformer = Transformer.from_crs(crs_lcc, crs_geo, always_xy=True)

        # 픽셀 인덱스를 투영 좌표로 변환
        xs = upper_left_e + pixel_size * np.arange(nx)         # 오른쪽으로 증가
        ys = upper_left_n - pixel_size * np.arange(ny)         # 아래로 갈수록 northing 감소

        X, Y = np.meshgrid(xs, ys)                             # (ny, nx)

        lon, lat = transformer.transform(X, Y)                 # (ny, nx)

    # 4) PNG 이미지 생성 (그레이스케일)
    #   - 간단히 min/max로 정규화, NaN은 0으로
    data_for_img = np.array(data, copy=True)
    data_for_img = np.where(np.isfinite(data_for_img), data_for_img, np.nan)

    vmin = np.nanpercentile(data_for_img, 2)
    vmax = np.nanpercentile(data_for_img, 98)
    if vmax == vmin:
        vmax = vmin + 1.0

    norm = (data_for_img - vmin) / (vmax - vmin)
    norm = np.clip(norm, 0.0, 1.0)
    img_arr = (norm * 255).astype(np.uint8)

    img = Image.fromarray(img_arr, mode="L")  # grayscale
    image_path = os.path.join("static", "current.png")
    img.save(image_path)
    
    # 해안선/국경선 오버레이 PNG 생성
    attrs = ds.__dict__
    coast_path = os.path.join("static", "coastlines.png")
    try:
        # generate_coastline_overlay(lat, lon, coast_path, nx, ny)        
        generate_coastline_overlay(attrs, nx, ny, coast_path)        
    except Exception as e:
        print("Coastline overlay 생성 중 오류:", e)
        coast_path = None

    # 전역 상태 업데이트
    CURRENT_DATA["data"] = data
    CURRENT_DATA["lat"] = lat
    CURRENT_DATA["lon"] = lon
    CURRENT_DATA["width"] = nx
    CURRENT_DATA["height"] = ny
    CURRENT_DATA["image_path"] = image_path
    CURRENT_DATA["coast_path"] = coast_path


@app.route("/", methods=["GET"])
def index():
    image_url = None
    coast_url = None
    width = height = None
    if CURRENT_DATA["image_path"] is not None:
        image_url = url_for("static", filename=os.path.basename(CURRENT_DATA["image_path"]))
        width = CURRENT_DATA["width"]
        height = CURRENT_DATA["height"]
        
    if CURRENT_DATA["coast_path"] is not None:
        coast_url = url_for("static", filename=os.path.basename(CURRENT_DATA["coast_path"]))

    return render_template_string(
        HTML_TEMPLATE,
        image_url=image_url,
        coast_url=coast_url,
        width=width,
        height=height
    )


@app.route("/upload", methods=["POST"])
def upload():
    file = request.files.get("file")
    if not file:
        return redirect(url_for("index"))

    # 업로드 파일을 임시로 저장
    upload_path = os.path.join("static", "uploaded.nc")
    file.save(upload_path)

    # NetCDF 분석 & 이미지/좌표 준비
    try:
        load_netcdf_and_prepare(upload_path)
    except Exception as e:
        return f"NetCDF 처리 중 오류 발생: {e}", 500

    return redirect(url_for("index"))


@app.route("/info", methods=["GET"])
def info():
    """
    쿼리로 들어온 x, y 픽셀 인덱스에 대해:
    - 위도/경도
    - 픽셀 값
    을 JSON으로 반환
    """
    if CURRENT_DATA["data"] is None:
        return jsonify({"error": "데이터가 로드되지 않았습니다."}), 400

    try:
        x = int(request.args.get("x", 0))
        y = int(request.args.get("y", 0))
    except ValueError:
        return jsonify({"error": "x, y는 정수여야 합니다."}), 400

    ny, nx = CURRENT_DATA["data"].shape
    if not (0 <= x < nx and 0 <= y < ny):
        return jsonify({"error": "x, y가 이미지 범위를 벗어났습니다."}), 400

    value = CURRENT_DATA["data"][y, x]
    lat = CURRENT_DATA["lat"][y, x] if CURRENT_DATA["lat"] is not None else None
    lon = CURRENT_DATA["lon"][y, x] if CURRENT_DATA["lon"] is not None else None

    # float32/float64는 JSON으로 바로 던지면 괜찮지만, NaN은 처리
    if isinstance(value, (np.floating, float)) and not np.isfinite(value):
        value_json = None
    else:
        # 그대로 보내도 되지만, 보기 좋게 float -> Python float 변환
        value_json = float(value) if isinstance(value, np.floating) else value

    lat_json = float(lat) if (lat is not None and np.isfinite(lat)) else None
    lon_json = float(lon) if (lon is not None and np.isfinite(lon)) else None

    region = find_region(lat_json, lon_json)

    return jsonify({
        "x": x,
        "y": y,
        "lat": lat_json,
        "lon": lon_json,
        "value": value_json,
        "region": region
    })


if __name__ == "__main__":
  import argparse

  parser = argparse.ArgumentParser()
  parser.add_argument("--port", type=int, default=5000)
  args = parser.parse_args()
  
  load_admin_regions()

  # 개발용 서버 실행
  app.run(host="0.0.0.0", port=args.port, debug=False)
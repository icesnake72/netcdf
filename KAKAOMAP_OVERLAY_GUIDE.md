# 카카오맵 오버레이 가이드

## 개요
NetCDF 파일에서 카카오맵 위에 직접 오버레이할 수 있는 순수 이미지를 생성합니다.

## 생성되는 이미지 형식

### 특징
- ✅ **순수 픽셀 데이터만** 저장
- ✅ **투명 배경** (PNG)
- ✅ **축, 제목, 컬러바 제거** - 카카오맵 위에 깔끔하게 오버레이
- ✅ **좌표 기반 투영** - lat, lon 좌표 사용
- ✅ **반투명 효과** - alpha=0.6

### 제거된 요소
- ❌ X, Y 축 라벨 및 눈금
- ❌ 그래프 제목
- ❌ 컬러바 (레전드)
- ❌ 모든 여백 (패딩, 마진)
- ❌ 프레임 및 테두리

## 카카오맵에서 사용하기

### 1. 이미지 경로 조회
```sql
SELECT i.image_path, i.width, i.height, f.filename
FROM netcdf_images i
JOIN netcdf_files f ON i.file_id = f.id
WHERE f.filename = 'gk2a_ami_le1b_vi006_ko005lc_skorea_202510201640.nc';
```

### 2. 카카오맵 ImageOverlay 사용 예시
```javascript
var mapContainer = document.getElementById('map'), // 지도를 표시할 div
    mapOption = {
        center: new kakao.maps.LatLng(37.5665, 126.9780), // 지도의 중심좌표
        level: 8 // 지도의 확대 레벨
    };

// 지도를 생성합니다
var map = new kakao.maps.Map(mapContainer, mapOption);

// 이미지 오버레이의 경계 좌표 설정
var imageBounds = new kakao.maps.LatLngBounds(
    new kakao.maps.LatLng(33.0, 124.0),  // 남서쪽 좌표
    new kakao.maps.LatLng(38.5, 132.0)   // 동북쪽 좌표
);

// 이미지 오버레이 생성
var imageOverlay = new kakao.maps.CustomOverlay({
    map: map,
    position: imageBounds.getCenter(),
    content: '<img src="generated_images/121/gk2a_ami_le1b_vi006_ko005lc_skorea_202510201640.png" style="width:100%;height:100%;">',
    yAnchor: 0.5,
    xAnchor: 0.5
});
```

### 3. 동적 ImageOverlay (실제 좌표 사용)
```javascript
// NetCDF 파일의 좌표 범위 가져오기
// 실제 좌표는 netCDF 파일의 lat, lon 변수에서 가져와야 함

var imageSrc = 'generated_images/121/gk2a_ami_le1b_vi006_ko005lc_skorea_202510201640.png';

// 좌표 범위 (실제 파일의 lat, lon 범위를 사용)
var swLat = 33.0;  // 남쪽
var swLng = 124.0;  // 서쪽
var neLat = 38.5;  // 북쪽
var neLng = 132.0;  // 동쪽

var imageBounds = new kakao.maps.LatLngBounds(
    new kakao.maps.LatLng(swLat, swLng),
    new kakao.maps.LatLng(neLat, neLng)
);

// 이미지 오버레이 생성
var imageOverlay = new kakao.maps.CustomOverlay({
    map: map,
    bounds: imageBounds,
    content: '<img src="' + imageSrc + '" style="width:100%;height:100%; opacity:0.8;">',
    zIndex: 1
});
```

## 이미지 스타일

### 투명도 조정
생성된 이미지는 `alpha=0.6`으로 설정되어 있어 카카오맵 위에 자연스럽게 오버레이됩니다.

추가 투명도 조절:
```javascript
// CSS를 통한 투명도 조절
content: '<img src="..." style="opacity:0.5;">'  // 더 투명하게
content: '<img src="..." style="opacity:0.9;">'  // 더 불투명하게
```

### 컬러맵 변경
기본 컬러맵은 `viridis`입니다. 다른 컬러맵을 사용하려면:
```python
# netcdf_database.py에서 변경
im = ax.pcolormesh(lon_2d, lat_2d, data, cmap='hot', alpha=0.6)
```

사용 가능한 컬러맵:
- `viridis` (기본) - 보라-노랑
- `hot` - 검정-빨강-노랑
- `cool` - 청록-자홍
- `jet` - 파랑-노랑-빨강
- `rainbow` - 무지개
- `turbo` - 연속 색상

## 파일 구조

```
generated_images/
├── 121/  # file_id
│   └── gk2a_ami_le1b_vi006_ko005lc_skorea_202510201640.png
└── 122/  # file_id
    └── gk2a_ami_le1b_vi006_ko005lc_skorea_202510201642.png
```

## 주의사항

1. **좌표 정보 필요**: 카카오맵에서 정확한 위치 표시를 위해 좌표 변수(lat, lon)가 필요합니다.

2. **이미지 크기**: DPI 설정에 따라 이미지 크기가 달라집니다. (현재: 150 DPI)

3. **투명 배경**: PNG 형식의 투명 배경을 지원하므로 지도 위에 자연스럽게 표시됩니다.

4. **GeoJSON 활용**: 좌표 데이터는 GeoJSON 형식으로도 추출되어 description에 저장됩니다.

## 예제 HTML

```html
<!DOCTYPE html>
<html>
<head>
    <script type="text/javascript" src="//dapi.kakao.com/v2/maps/sdk.js?appkey=YOUR_APP_KEY"></script>
</head>
<body>
    <div id="map" style="width:100%;height:500px;"></div>
    
    <script>
    var mapContainer = document.getElementById('map');
    var mapOption = {
        center: new kakao.maps.LatLng(35.5, 128.0),
        level: 7
    };
    var map = new kakao.maps.Map(mapContainer, mapOption);

    // NetCDF 이미지 오버레이
    var imageBounds = new kakao.maps.LatLngBounds(
        new kakao.maps.LatLng(33.0, 124.0),
        new kakao.maps.LatLng(38.5, 132.0)
    );
    
    var marker = new kakao.maps.CustomOverlay({
        map: map,
        bounds: imageBounds,
        content: '<img src="generated_images/121/gk2a_ami_le1b_vi006_ko005lc_skorea_202510201640.png" style="width:100%;height:100%;">',
        zIndex: 1
    });
    </script>
</body>
</html>
```


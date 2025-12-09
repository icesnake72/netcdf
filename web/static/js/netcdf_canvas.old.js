// static/js/netcdf_canvas.js

let map;
let canvas;
let ctx;
let gridData = null;

function initMap() {
  const container = document.getElementById('map');
  const options = {
    center: new kakao.maps.LatLng(INITIAL_CENTER.lat, INITIAL_CENTER.lng),
    level: 7
  };
  map = new kakao.maps.Map(container, options);

  // ★★★ 핵심 추가 부분 ★★★  
  addNetCDFTileOverlay(NETCDF_FILE_ID);
}

// ★★★ 타일 레이어 생성 함수 ★★★
function addNetCDFTileOverlay() {

  const tileUrlTemplate =
    `/static/tiles/${NETCDF_FILE_ID}/${NETCDF_VARIABLE_ID}/{z}/{x}/{y}.png`;

  // 사용자 정의 타일 로더 함수
  const tileSource = new kakao.maps.ImageTileSource({
    width: 256,
    height: 256,
    getImageTile: function (x, y, z, tile) {
      const img = document.createElement("img");

      img.src = tileUrlTemplate
        .replace("{z}", z)
        .replace("{x}", x)
        .replace("{y}", y);

      img.width = 256;
      img.height = 256;
      img.onload = () => tile.appendChild(img);

      return tile;
    }
  });

  // 타일 오버레이 생성
  const overlay = new kakao.maps.TileOverlay({
    tileSource: tileSource,
    opacity: 0.8
  });

  // 지도에 추가
  overlay.setMap(map);
}

// function initMap() {
//   const container = document.getElementById('map');
//   const options = {
//     center: new kakao.maps.LatLng(INITIAL_CENTER.lat, INITIAL_CENTER.lng),
//     level: 7
//   };
//   map = new kakao.maps.Map(container, options);

//   canvas = document.getElementById('netcdf-canvas');
//   ctx = canvas.getContext('2d');

//   // 맵 이동/줌 후 그리드 다시 위치/스케일 계산
//   kakao.maps.event.addListener(map, 'idle', redrawOverlay);

//   // 최초 데이터 로드
//   fetchGridData();
// }

// function fetchGridData() {
//   fetch(`/netcdf/api/${NETCDF_FILE_ID}/grid`)
//     .then(res => res.json())
//     .then(data => {
//       if (data.error) {
//         console.error(data.error);
//         return;
//       }
//       gridData = data;
//       redrawOverlay();
//     })
//     .catch(err => console.error('grid fetch error', err));
// }

// value(0~1) → 색상(R,G,B) 변환 (간단한 blue→red gradient 예시)
// function valueToColor(v) {
//   // 0~1 범위 확신
//   v = Math.max(0, Math.min(1, v));

//   // 간단: blue(0) -> cyan -> green -> yellow -> red(1)
//   const r = Math.round(255 * v);
//   const g = Math.round(255 * (1 - Math.abs(v - 0.5) * 2)); // 가운데가 가장 밝음
//   const b = Math.round(255 * (1 - v));
//   return `rgb(${r},${g},${b})`;
// }

// function redrawOverlay() {
//   if (!map || !gridData || !gridData.lat_min || !gridData.lat_max ||
//       !gridData.lon_min || !gridData.lon_max) {
//     return;
//   }

//   const proj = map.getProjection();
//   const mapContainer = document.getElementById('map-container');
//   const mapRect = mapContainer.getBoundingClientRect();

//   const swLatLng = new kakao.maps.LatLng(gridData.lat_min, gridData.lon_min);
//   const neLatLng = new kakao.maps.LatLng(gridData.lat_max, gridData.lon_max);

//   const swPoint = proj.containerPointFromCoords(swLatLng);
//   const nePoint = proj.containerPointFromCoords(neLatLng);

//   // Kakao에서 y좌표는 아래로 증가
//   const width = Math.abs(nePoint.x - swPoint.x);
//   const height = Math.abs(swPoint.y - nePoint.y);

//   // Canvas 위치/크기 재설정
//   canvas.width = Math.max(1, Math.floor(width));
//   canvas.height = Math.max(1, Math.floor(height));
//   canvas.style.left = Math.min(swPoint.x, nePoint.x) + 'px';
//   canvas.style.top = Math.min(swPoint.y, nePoint.y) + 'px';

//   // 그리드 크기
//   const gw = gridData.width;
//   const gh = gridData.height;
//   const values = gridData.values;

//   const cellW = width / gw;
//   const cellH = height / gh;

//   // 각 픽셀 값 → 색상 → 사각형으로 그리기
//   for (let i = 0; i < gh; i++) {
//     const row = values[i];
//     for (let j = 0; j < gw; j++) {
//       const v = row[j];  // 0~1 정규화 값
//       ctx.fillStyle = valueToColor(v);
//       ctx.fillRect(j * cellW, i * cellH, cellW + 1, cellH + 1);
//     }
//   }
// }

// 페이지 로드 후 맵 초기화
window.addEventListener('load', initMap);
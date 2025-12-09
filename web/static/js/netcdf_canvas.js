// static/js/netcdf_canvas.js

let map;
let canvas;
let ctx;
let overlayImage;
let imageLoaded = false;
let overlayVisible = true;  // 오버레이 표시 상태
let overlayOpacity = 0.7;   // 오버레이 투명도 (0.0 ~ 1.0)
let gridData = null;        // NetCDF 그리드 데이터
let gridLoaded = false;     // 그리드 데이터 로드 여부

function initMap() {
  // 1. 지도 생성
  const container = document.getElementById('map');

  // NetCDF 데이터 영역의 중심 계산
  const centerLat = (NETCDF_META.lat_min + NETCDF_META.lat_max) / 2;
  const centerLng = (NETCDF_META.lon_min + NETCDF_META.lon_max) / 2;

  // 영역의 크기에 따라 적절한 줌 레벨 계산
  const latDiff = NETCDF_META.lat_max - NETCDF_META.lat_min;
  const lngDiff = NETCDF_META.lon_max - NETCDF_META.lon_min;

  // 영역이 클수록 줌 레벨이 커야 함 (카카오맵: 1=가장확대, 14=가장축소)
  let zoomLevel;
  if (latDiff > 10 || lngDiff > 15) {
    zoomLevel = 10; // 넓은 영역 (한반도 전체)
  } else if (latDiff > 5 || lngDiff > 8) {
    zoomLevel = 8; // 중간 영역
  } else {
    zoomLevel = 7; // 좁은 영역
  }

  const options = {
    center: new kakao.maps.LatLng(centerLat, centerLng),
    level: zoomLevel,
    draggable: true,  // 드래그 활성화
    scrollwheel: true, // 마우스 휠 줌 활성화
    disableDoubleClick: false, // 더블클릭 줌 활성화
    disableDoubleClickZoom: false
  };
  map = new kakao.maps.Map(container, options);

  // 지도 컨트롤 추가
  const zoomControl = new kakao.maps.ZoomControl();
  map.addControl(zoomControl, kakao.maps.ControlPosition.RIGHT);

  console.log(`지도 초기화 완료: 중심(${centerLat.toFixed(2)}, ${centerLng.toFixed(2)}), 줌레벨=${zoomLevel}`);

  // 초기 줌 레벨 표시
  updateZoomLevel();

  // 2. 캔버스 준비
  canvas = document.getElementById('netcdf-canvas');
  ctx = canvas.getContext('2d');

  resizeCanvas();

  // 3. NetCDF 오버레이 이미지 로드
  overlayImage = new Image();
  overlayImage.src = NETCDF_IMAGE_URL;
  overlayImage.onload = () => {
    imageLoaded = true;
    redrawOverlay();
  };

  // 3-1. NetCDF 그리드 데이터 로드 (줌 레벨 4~10에서 사용)
  fetch(`/netcdf/api/${NETCDF_FILE_ID}/grid`)
    .then(res => res.json())
    .then(data => {
      gridData = data;
      gridLoaded = true;
      console.log(`그리드 데이터 로드 완료: ${data.width}x${data.height}`);
      redrawOverlay();
    })
    .catch(error => {
      console.error('그리드 데이터 로드 실패:', error);
    });

  // 4. 지도 이동/줌 끝날 때마다 다시 그리기 및 줌 레벨 업데이트
  kakao.maps.event.addListener(map, 'idle', function() {
    redrawOverlay();
    updateZoomLevel();
  });

  // 5. 창 크기 변경 시 캔버스 크기 재조정 후 다시 그림
  window.addEventListener('resize', () => {
    resizeCanvas();
    redrawOverlay();
  });

  // 6. 클릭 시 해당 지점의 LatLng 및 이미지 좌표 찍기
  // 캔버스는 pointer-events: none이므로 지도 자체에 클릭 이벤트 등록
  kakao.maps.event.addListener(map, 'click', function(mouseEvent) {
    const latLng = mouseEvent.latLng;
    const lat = latLng.getLat();
    const lng = latLng.getLng();

    console.log('Map clicked LatLng:', lat, lng);

    // NetCDF 영역 체크
    const latMin = NETCDF_META.lat_min;
    const latMax = NETCDF_META.lat_max;
    const lonMin = NETCDF_META.lon_min;
    const lonMax = NETCDF_META.lon_max;

    if (lat < latMin || lat > latMax || lng < lonMin || lng > lonMax) {
      console.log('클릭 지점이 NetCDF 이미지 영역 밖입니다.');
      hideDataInfo();
      return;
    }

    // 백엔드 API 호출하여 데이터 가져오기
    fetch(`/netcdf/api/${NETCDF_FILE_ID}/value?lat=${lat}&lng=${lng}`)
      .then(res => {
        if (!res.ok) {
          throw new Error('데이터 조회 실패');
        }
        return res.json();
      })
      .then(data => {
        console.log('데이터:', data);
        showDataInfo(data);
      })
      .catch(error => {
        console.error('API 오류:', error);
        hideDataInfo();
      });
  });

  // 7. 드래그 관련 기본 동작 방지
  canvas.addEventListener('dragstart', (e) => e.preventDefault());
  canvas.addEventListener('selectstart', (e) => e.preventDefault());

  // 8. 지도 컨테이너의 기본 드래그 동작 방지
  const mapContainer = document.getElementById('map-container');
  mapContainer.addEventListener('dragstart', (e) => e.preventDefault());
  mapContainer.addEventListener('selectstart', (e) => e.preventDefault());

  // 9. 오버레이 토글 버튼 이벤트 리스너
  const toggleBtn = document.getElementById('toggle-overlay-btn');
  if (toggleBtn) {
    toggleBtn.addEventListener('click', toggleOverlay);
  }

  // 10. 투명도 슬라이더 이벤트 리스너
  const opacitySlider = document.getElementById('opacity-slider');
  const opacityValue = document.getElementById('opacity-value');
  if (opacitySlider && opacityValue) {
    opacitySlider.addEventListener('input', (e) => {
      const value = parseInt(e.target.value);
      overlayOpacity = value / 100;  // 0~100을 0.0~1.0으로 변환
      opacityValue.textContent = `${value}%`;
      redrawOverlay();
    });
  }
}

// 캔버스를 #map-container 크기에 맞추기
function resizeCanvas() {
  const container = document.getElementById('map-container');
  const rect = container.getBoundingClientRect();

  // 실제 픽셀 사이즈
  canvas.width = rect.width;
  canvas.height = rect.height;
}

// 지도 Bounds / Projection 을 이용해서 이미지 또는 그리드 그리기
function redrawOverlay() {
  if (!map) return;

  // 캔버스 초기화
  ctx.clearRect(0, 0, canvas.width, canvas.height);

  // 오버레이가 숨김 상태면 그리지 않음
  if (!overlayVisible) return;

  // 현재 줌 레벨 확인
  const zoomLevel = map.getLevel();

  // 줌 레벨 4~10: 그리드 렌더링
  if (zoomLevel >= 4 && zoomLevel <= 10 && gridLoaded && gridData) {
    drawGrid();
  }
  // 그 외 줌 레벨: 이미지 오버레이
  else if (imageLoaded) {
    drawImageOverlay();
  }
}

// 이미지 오버레이 그리기 (기존 로직)
function drawImageOverlay() {
  if (!imageLoaded) return;

  const proj = map.getProjection();
  const bounds = map.getBounds();

  const sw = bounds.getSouthWest(); // 남서
  const ne = bounds.getNorthEast(); // 북동

  const swPoint = proj.pointFromCoords(sw);
  const nePoint = proj.pointFromCoords(ne);

  // 지도 좌표계 → 캔버스 좌표계 변환 함수
  function worldToCanvas(point) {
    const xRatio = (point.x - swPoint.x) / (nePoint.x - swPoint.x);
    const yRatio = (nePoint.y - point.y) / (nePoint.y - swPoint.y); // y 반전

    return {
      x: xRatio * canvas.width,
      y: yRatio * canvas.height
    };
  }

  // NetCDF 이미지의 실제 lat/lon 범위
  const imgSWLatLng = new kakao.maps.LatLng(NETCDF_META.lat_min, NETCDF_META.lon_min);
  const imgNELatLng = new kakao.maps.LatLng(NETCDF_META.lat_max, NETCDF_META.lon_max);

  const imgSWPoint = proj.pointFromCoords(imgSWLatLng);
  const imgNEPoint = proj.pointFromCoords(imgNELatLng);

  const imgSWCanvas = worldToCanvas(imgSWPoint);
  const imgNECanvas = worldToCanvas(imgNEPoint);

  const drawX = imgSWCanvas.x;
  const drawY = imgNECanvas.y; // top
  const drawW = imgNECanvas.x - imgSWCanvas.x;
  const drawH = imgSWCanvas.y - imgNECanvas.y;

  // 지도 위에 설정된 투명도로 덧그리기
  ctx.save();
  ctx.globalAlpha = overlayOpacity;  // 슬라이더로 조절된 투명도 사용
  ctx.drawImage(
    overlayImage,
    0, 0, overlayImage.width, overlayImage.height, // 원본 전체
    drawX, drawY, drawW, drawH                      // 지도 위 위치
  );
  ctx.restore();
}

// 그리드 렌더링 (줌 레벨 4~10에서 사용)
// 뷰포트 컬링 최적화: 현재 보이는 영역의 셀만 렌더링
function drawGrid() {
  if (!gridData) return;

  const proj = map.getProjection();
  const bounds = map.getBounds();

  const sw = bounds.getSouthWest();  // 현재 뷰포트 남서쪽 좌표
  const ne = bounds.getNorthEast();  // 현재 뷰포트 북동쪽 좌표

  const swPoint = proj.pointFromCoords(sw);
  const nePoint = proj.pointFromCoords(ne);

  // 지도 좌표계 → 캔버스 좌표계 변환 함수
  function worldToCanvas(point) {
    const xRatio = (point.x - swPoint.x) / (nePoint.x - swPoint.x);
    const yRatio = (nePoint.y - point.y) / (nePoint.y - swPoint.y);

    return {
      x: xRatio * canvas.width,
      y: yRatio * canvas.height
    };
  }

  const latMin = gridData.lat_min;
  const latMax = gridData.lat_max;
  const lonMin = gridData.lon_min;
  const lonMax = gridData.lon_max;

  const gridWidth = gridData.width;
  const gridHeight = gridData.height;
  const values = gridData.values;

  // 각 그리드 셀의 크기 계산
  const cellLatSize = (latMax - latMin) / gridHeight;
  const cellLonSize = (lonMax - lonMin) / gridWidth;

  // ========================================
  // 뷰포트 컬링: 현재 보이는 영역의 행/열 범위 계산
  // ========================================

  // 현재 뷰포트의 lat/lng 범위
  const viewportLatMin = sw.getLat();
  const viewportLatMax = ne.getLat();
  const viewportLonMin = sw.getLng();
  const viewportLonMax = ne.getLng();

  // 뷰포트와 그리드 데이터 영역의 교집합 계산
  const visibleLatMin = Math.max(viewportLatMin, latMin);
  const visibleLatMax = Math.min(viewportLatMax, latMax);
  const visibleLonMin = Math.max(viewportLonMin, lonMin);
  const visibleLonMax = Math.min(viewportLonMax, lonMax);

  // 뷰포트가 그리드 영역과 겹치지 않으면 렌더링 안 함
  if (visibleLatMin >= visibleLatMax || visibleLonMin >= visibleLonMax) {
    return;
  }

  // 보이는 영역의 그리드 행/열 인덱스 범위 계산
  // row: 위쪽(latMax)이 0, 아래쪽(latMin)이 gridHeight-1
  const startRow = Math.floor((latMax - visibleLatMax) / cellLatSize);
  const endRow = Math.ceil((latMax - visibleLatMin) / cellLatSize);

  // col: 왼쪽(lonMin)이 0, 오른쪽(lonMax)이 gridWidth-1
  const startCol = Math.floor((visibleLonMin - lonMin) / cellLonSize);
  const endCol = Math.ceil((visibleLonMax - lonMin) / cellLonSize);

  // 인덱스 범위를 그리드 크기 내로 제한
  const rowStart = Math.max(0, startRow);
  const rowEnd = Math.min(gridHeight, endRow);
  const colStart = Math.max(0, startCol);
  const colEnd = Math.min(gridWidth, endCol);

  // 렌더링할 셀 개수 계산 (디버깅용)
  const cellCount = (rowEnd - rowStart) * (colEnd - colStart);
  console.log(`뷰포트 컬링: ${cellCount}개 셀 렌더링 (전체: ${gridWidth * gridHeight}개)`);

  ctx.save();

  // 보이는 영역의 그리드 셀만 순회하며 사각형 그리기
  for (let row = rowStart; row < rowEnd; row++) {
    for (let col = colStart; col < colEnd; col++) {
      const normalizedValue = values[row][col];

      // NaN이나 유효하지 않은 값은 건너뛰기
      if (isNaN(normalizedValue) || normalizedValue === null) continue;

      // 셀의 4개 모서리 좌표 계산
      const cellLatTop = latMax - row * cellLatSize;
      const cellLatBottom = latMax - (row + 1) * cellLatSize;
      const cellLonLeft = lonMin + col * cellLonSize;
      const cellLonRight = lonMin + (col + 1) * cellLonSize;

      // 4개 모서리를 카카오맵 LatLng로 변환
      const topLeft = new kakao.maps.LatLng(cellLatTop, cellLonLeft);
      const topRight = new kakao.maps.LatLng(cellLatTop, cellLonRight);
      const bottomRight = new kakao.maps.LatLng(cellLatBottom, cellLonRight);
      const bottomLeft = new kakao.maps.LatLng(cellLatBottom, cellLonLeft);

      // LatLng → 지도 좌표 → 캔버스 좌표 변환
      const topLeftPoint = proj.pointFromCoords(topLeft);
      const topRightPoint = proj.pointFromCoords(topRight);
      const bottomRightPoint = proj.pointFromCoords(bottomRight);
      const bottomLeftPoint = proj.pointFromCoords(bottomLeft);

      const topLeftCanvas = worldToCanvas(topLeftPoint);
      const topRightCanvas = worldToCanvas(topRightPoint);
      const bottomRightCanvas = worldToCanvas(bottomRightPoint);
      const bottomLeftCanvas = worldToCanvas(bottomLeftPoint);

      // 값을 색상으로 변환 (0~1 범위의 정규화된 값 사용)
      const color = valueToColor(normalizedValue);

      // 사각형 그리기
      ctx.fillStyle = color;
      ctx.globalAlpha = overlayOpacity;
      ctx.beginPath();
      ctx.moveTo(topLeftCanvas.x, topLeftCanvas.y);
      ctx.lineTo(topRightCanvas.x, topRightCanvas.y);
      ctx.lineTo(bottomRightCanvas.x, bottomRightCanvas.y);
      ctx.lineTo(bottomLeftCanvas.x, bottomLeftCanvas.y);
      ctx.closePath();
      ctx.fill();

      // 그리드 경계선 그리기 (얇은 선)
      ctx.strokeStyle = 'rgba(0, 0, 0, 0.2)';
      ctx.lineWidth = 0.5;
      ctx.globalAlpha = 1.0;
      ctx.stroke();
    }
  }

  ctx.restore();
}

// 정규화된 값(0~1)을 색상으로 변환
function valueToColor(normalizedValue) {
  // 블루-그린-옐로우-레드 그라데이션
  if (normalizedValue < 0.25) {
    // 블루 → 시안
    const t = normalizedValue / 0.25;
    const r = 0;
    const g = Math.floor(t * 255);
    const b = 255;
    return `rgb(${r}, ${g}, ${b})`;
  } else if (normalizedValue < 0.5) {
    // 시안 → 그린
    const t = (normalizedValue - 0.25) / 0.25;
    const r = 0;
    const g = 255;
    const b = Math.floor((1 - t) * 255);
    return `rgb(${r}, ${g}, ${b})`;
  } else if (normalizedValue < 0.75) {
    // 그린 → 옐로우
    const t = (normalizedValue - 0.5) / 0.25;
    const r = Math.floor(t * 255);
    const g = 255;
    const b = 0;
    return `rgb(${r}, ${g}, ${b})`;
  } else {
    // 옐로우 → 레드
    const t = (normalizedValue - 0.75) / 0.25;
    const r = 255;
    const g = Math.floor((1 - t) * 255);
    const b = 0;
    return `rgb(${r}, ${g}, ${b})`;
  }
}


// 데이터 정보 패널 표시
function showDataInfo(data) {
  const panel = document.getElementById('data-info-panel');

  // 데이터 업데이트
  document.getElementById('info-lat').textContent = data.lat.toFixed(4) + '°';
  document.getElementById('info-lng').textContent = data.lng.toFixed(4) + '°';
  document.getElementById('info-value').textContent = data.actual_value.toFixed(2);
  document.getElementById('info-variable').textContent = data.variable_id || '-';
  document.getElementById('info-datetime').textContent = data.observation_datetime
    ? new Date(data.observation_datetime).toLocaleString('ko-KR')
    : '-';

  // 패널 표시
  panel.classList.add('visible');
}

// 데이터 정보 패널 숨김
function hideDataInfo() {
  const panel = document.getElementById('data-info-panel');
  panel.classList.remove('visible');
}

// 줌 레벨 업데이트 함수
function updateZoomLevel() {
  if (!map) return;

  const level = map.getLevel();
  const zoomLevelElement = document.getElementById('zoom-level-value');

  if (zoomLevelElement) {
    zoomLevelElement.textContent = level;
  }
}

// 오버레이 토글 함수
function toggleOverlay() {
  overlayVisible = !overlayVisible;

  const toggleBtn = document.getElementById('toggle-overlay-btn');
  const btnText = toggleBtn.querySelector('.btn-text');
  const opacityControl = document.getElementById('opacity-control');

  if (overlayVisible) {
    // 오버레이 보이기
    toggleBtn.classList.add('active');
    btnText.textContent = '오버레이 숨기기';
    // 투명도 슬라이더 표시
    if (opacityControl) {
      opacityControl.classList.remove('hidden');
    }
  } else {
    // 오버레이 숨기기
    toggleBtn.classList.remove('active');
    btnText.textContent = '오버레이 보기';
    // 투명도 슬라이더 숨김
    if (opacityControl) {
      opacityControl.classList.add('hidden');
    }
  }

  // 캔버스 다시 그리기
  redrawOverlay();
}

// HTML에서 스크립트 로드 후 자동 실행
window.onload = initMap;





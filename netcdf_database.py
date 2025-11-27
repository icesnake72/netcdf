#!/usr/bin/env python3
"""
NetCDF 파일을 데이터베이스에 저장하는 모듈
"""

import mysql.connector
from mysql.connector import Error
from pathlib import Path
from datetime import datetime
import logging
import re
import json
import os
import numpy as np
from config import DB_CONFIG, IMAGE_FORMAT, IMAGE_DPI, GENERATE_IMAGES

try:
  from pyproj import CRS, Transformer  # type: ignore
  PYPROJ_AVAILABLE = True
except ImportError:
  PYPROJ_AVAILABLE = False
  logging.warning("pyproj 라이브러리가 설치되어 있지 않습니다. Lambert 투영 좌표를 위경도로 변환할 수 없습니다.")

# NetCDF 라이브러리 import (선택적)
try:
  import netCDF4
  NETCDF_AVAILABLE = True
except ImportError:
  NETCDF_AVAILABLE = False
  logging.warning("netCDF4 라이브러리가 설치되지 않았습니다. 파일 크기만 저장합니다.")

# Matplotlib 라이브러리 import (선택적)
try:
  import matplotlib
  matplotlib.use('Agg')  # GUI 없이 사용
  import matplotlib.pyplot as plt
  from matplotlib.colors import LinearSegmentedColormap
  MATPLOTLIB_AVAILABLE = True
except ImportError:
  MATPLOTLIB_AVAILABLE = False
  logging.warning("matplotlib 라이브러리가 설치되지 않았습니다. 이미지 생성이 비활성화됩니다.")

# 로깅 설정
logging.basicConfig(
  level=logging.INFO,
  format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


def parse_filename(filename):
  """
  파일명에서 정보를 추출합니다.
  
  지원하는 파일명 패턴:
  1. gk2a_ami_le1b_vi006_ko005lc_skorea_202510201640.nc (언더스코어 구분)
  2. gk2aamile1bsw038ko020lc202510171500.nc (붙어있는 형식)
  
  Args:
    filename (str): 파일명
  
  Returns:
    dict: 파싱된 정보 딕셔너리
  
  Raises:
    ValueError: 파일명 형식이 올바르지 않은 경우
  """
  # 확장자 제거
  base_name = filename.replace('.nc', '')
  
  # 언더스코어로 분리 (첫 번째 형식)
  if '_' in base_name:
    parts = base_name.split('_')
    
    if len(parts) < 7:
      raise ValueError(f"파일명 형식이 올바르지 않습니다: {filename}")
    
    satellite = parts[0]
    sensor = parts[1]
    data_level = parts[2]
    variable_id = parts[3]
    region_code = parts[4]
    region_name = parts[5]
    datetime_str = parts[6]
    
  else:
    # 붙어있는 형식 (두 번째 형식)
    # 예: gk2aamile1bsw038ko020lc202510171500.nc
    # 패턴: gk2a + ami + le1b + sw038 + ko020 + lc + 날짜
    
    if not base_name.startswith('gk2a'):
      raise ValueError(f"파일명이 gk2a로 시작하지 않습니다: {filename}")
    
    # gk2a 제거
    remaining = base_name[4:]  # amile1bsw038ko020lc202510171500
    
    # 날짜 추출 (끝에서 12자리)
    datetime_str = remaining[-12:]  # 202510171500
    remaining = remaining[:-12]  # amile1bsw038ko020lc
    
    # 나머지에서 정보 추출
    # 패턴: amile1b + sw038 + ko020 + lc
    # ami는 고정, le1b는 고정
    satellite = 'gk2a'
    
    # ami 찾기 (처음 세 글자)
    if not remaining.startswith('ami'):
      raise ValueError(f"sensor를 찾을 수 없습니다: {filename}")
    
    sensor = 'ami'
    remaining = remaining[3:]  # le1bsw038ko020lc
    
    # le1b 찾기
    if not remaining.startswith('le1b'):
      raise ValueError(f"data_level을 찾을 수 없습니다: {filename}")
    
    data_level = 'le1b'
    remaining = remaining[4:]  # sw038ko020lc
    
    # variable_id 찾기 (예: sw038, vi006 등)
    var_match = re.match(r'^(sw\d+|vi\d+)(.*)', remaining)
    if not var_match:
      raise ValueError(f"variable_id를 찾을 수 없습니다: {filename}")
    
    variable_id = var_match.group(1)
    remaining = var_match.group(2)  # ko020lc
    
    # region_code 찾기 (예: ko020)
    region_match = re.match(r'^(ko\d+)(.*)', remaining)
    if not region_match:
      raise ValueError(f"region_code를 찾을 수 없습니다: {filename}")
    
    region_code = region_match.group(1)
    remaining = region_match.group(2)  # lc
    
    # region_name 찾기 (남은 부분)
    if remaining:
      region_name = remaining
    else:
      region_name = 'unknown'
  
  # 날짜시간 파싱 (YYYYMMDDHHmm)
  if len(datetime_str) != 12:
    raise ValueError(f"날짜시간 형식이 올바르지 않습니다: {datetime_str}")
  
  year = datetime_str[0:4]
  month = datetime_str[4:6]
  day = datetime_str[6:8]
  hour = datetime_str[8:10]
  minute = datetime_str[10:12]
  
  observation_datetime = f"{year}-{month}-{day} {hour}:{minute}:00"
  observation_date = f"{year}-{month}-{day}"
  observation_time = f"{hour}:{minute}:00"
  
  return {
    'filename': filename,
    'satellite': satellite,
    'sensor': sensor,
    'data_level': data_level,
    'variable_id': variable_id,
    'region_code': region_code,
    'region_name': region_name,
    'observation_datetime': observation_datetime,
    'observation_date': observation_date,
    'observation_time': observation_time
  }


def extract_netcdf_metadata(filepath):
  """
  NetCDF 파일에서 메타데이터를 추출합니다.
  
  Args:
    filepath (str): NetCDF 파일 경로
  
  Returns:
    dict: 추출된 메타데이터
  """
  metadata = {
    'file_size': None,
    'variable_count': 0,
    'dimension_count': 0,
    'variables': [],
    'dimensions': [],
    'global_attributes': {},
    'has_coordinates': False
  }
  
  # 파일 크기
  try:
    if os.path.exists(filepath):
      metadata['file_size'] = os.path.getsize(filepath)
  except Exception as e:
    logger.warning(f"파일 크기 추출 실패: {e}")
  
  # NetCDF 파일 메타데이터 추출
  if not NETCDF_AVAILABLE:
    logger.debug("netCDF4 라이브러리 없음 - 파일 크기만 기록")
    return metadata
  
  try:
    with netCDF4.Dataset(filepath, 'r') as nc:
      # 변수 목록
      metadata['variable_count'] = len(nc.variables)
      metadata['variables'] = list(nc.variables.keys())
      
      # 차원 정보
      metadata['dimension_count'] = len(nc.dimensions)
      dimensions_info = {}
      for dim_name, dim in nc.dimensions.items():
        dimensions_info[dim_name] = {
          'size': dim.size,
          'isunlimited': dim.isunlimited()
        }
      metadata['dimensions'] = dimensions_info
      
      # 글로벌 속성
      global_attrs = {}
      for attr in nc.ncattrs():
        try:
          attr_value = getattr(nc, attr)
          # 크기가 큰 속성은 제외
          if isinstance(attr_value, (int, float, str)):
            global_attrs[attr] = str(attr_value)[:200]  # 최대 200자
        except Exception:
          pass
      metadata['global_attributes'] = global_attrs
      
      # 좌표계 정보 확인
      coord_vars = ['lat', 'lon', 'latitude', 'longitude', 'x', 'y']
      metadata['has_coordinates'] = any(
        coord in nc.variables for coord in coord_vars
      )
      
      # 데이터 시간 범위 (가능한 경우)
      # TODO: 파일 내용에서 시간 정보 추출
      
  except Exception as e:
    logger.warning(f"NetCDF 파일 읽기 실패: {filepath} - {e}")
  
  return metadata


def extract_coordinates(nc):
  """
  NetCDF 파일에서 좌표 변수를 추출합니다.
  
  Args:
    nc: netCDF4.Dataset 객체
  
  Returns:
    tuple: (lon, lat) 좌표 배열
  """
  lon = None
  lat = None
  
  # 사용 가능한 모든 변수명 출력 (디버깅)
  all_vars = list(nc.variables.keys())
  logger.info(f"NetCDF 파일 변수 목록: {all_vars}")
  
  # 경도 찾기 (더 많은 변수명 시도)
  lon_names = ['lon', 'longitude', 'x', 'longitude_center', 'lon_center', 'longitude_bounds', 'lon_bounds']
  for name in lon_names:
    if name in nc.variables:
      lon = nc.variables[name][:]
      logger.info(f"✅ 경도 변수 발견: {name}, shape={lon.shape}, min={np.min(lon) if hasattr(lon, '__len__') else lon}, max={np.max(lon) if hasattr(lon, '__len__') else lon}")
      break
  
  # 위도 찾기 (더 많은 변수명 시도)
  lat_names = ['lat', 'latitude', 'y', 'latitude_center', 'lat_center', 'latitude_bounds', 'lat_bounds']
  for name in lat_names:
    if name in nc.variables:
      lat = nc.variables[name][:]
      logger.info(f"✅ 위도 변수 발견: {name}, shape={lat.shape}, min={np.min(lat) if hasattr(lat, '__len__') else lat}, max={np.max(lat) if hasattr(lat, '__len__') else lat}")
      break
  
  # 차원명으로도 찾기 시도
  if lon is None:
    dims = list(nc.dimensions.keys())
    logger.info(f"차원 목록: {dims}")
    for dim_name in dims:
      if dim_name.lower() in ['lon', 'longitude', 'x']:
        if dim_name in nc.variables:
          lon = nc.variables[dim_name][:]
          logger.info(f"✅ 차원에서 경도 발견: {dim_name}")
          break
  
  if lat is None:
    for dim_name in dims:
      if dim_name.lower() in ['lat', 'latitude', 'y']:
        if dim_name in nc.variables:
          lat = nc.variables[dim_name][:]
          logger.info(f"✅ 차원에서 위도 발견: {dim_name}")
          break
  
  if lon is None:
    logger.warning(f"⚠️ 경도 변수를 찾을 수 없습니다. 사용 가능한 변수: {all_vars}")
  if lat is None:
    logger.warning(f"⚠️ 위도 변수를 찾을 수 없습니다. 사용 가능한 변수: {all_vars}")
  
  return lon, lat


def extract_coordinates_from_attributes(nc):
  """
  NetCDF 파일의 글로벌 속성에서 좌표 정보를 추출합니다.
  투영 정보가 있는 경우 투영 좌표를 지리 좌표로 변환합니다.
  
  Args:
    nc: netCDF4.Dataset 객체
  
  Returns:
    tuple: (lon_min, lon_max, lat_min, lat_max) 좌표 범위 또는 None
  """
  try:
    # Lambert Conformal Conic 투영 정보 확인
    if hasattr(nc, 'projection_type') and nc.projection_type == 'lambert_conformal_conic':
      # 투영 좌표에서 지리 좌표로 변환
      central_meridian = float(getattr(nc, 'central_meridian', 126.0))
      origin_latitude = float(getattr(nc, 'origin_latitude', 38.0))
      
      # 파일명에서 지역 코드 추출 (ko005lc, ko020lc 등)
      filename = getattr(nc, 'file_name', '')
      
      # 한국 지역의 대략적인 범위 사용
      # GK-2A AMI 데이터는 한국 주변 지역을 커버
      if 'ko' in filename.lower() or 'skorea' in filename.lower():
        # 한국 지역 대략적 범위
        lon_min = 124.0
        lon_max = 132.0
        lat_min = 33.0
        lat_max = 43.0
        
        logger.info(f"한국 지역 좌표 범위 사용: lon=[{lon_min}, {lon_max}], lat=[{lat_min}, {lat_max}]")
        return lon_min, lon_max, lat_min, lat_max
    
    # 투영 정보가 있지만 지역 코드가 없는 경우
    if hasattr(nc, 'projection_type'):
      # 기본적으로 한국 주변 범위 사용
      logger.info(f"투영 타입 발견: {nc.projection_type}, 기본 한국 범위 사용")
      return 124.0, 132.0, 33.0, 43.0
    
    return None
    
  except Exception as e:
    logger.warning(f"속성에서 좌표 추출 실패: {e}")
    return None


def transform_lambert_corners_to_latlon(nc):
  """
  Lambert Conformal Conic 투영 정보를 사용해 4개 모서리를 위경도로 변환합니다.
  
  Args:
    nc: netCDF4.Dataset 객체
  
  Returns:
    dict | None: {
      'corner_points': [{'name': 'SW', 'lat': float, 'lng': float}, ...],
      'bounds': {'sw': {...}, 'ne': {...}},
      'center': {'lat': float, 'lng': float}
    } 또는 변환 불가 시 None
  """
  if not PYPROJ_AVAILABLE:
    logger.warning("pyproj 미설치로 Lambert 투영 좌표를 변환할 수 없습니다.")
    return None
  
  required_attrs = [
    'standard_parallel1', 'standard_parallel2',
    'origin_latitude', 'central_meridian',
    'upper_left_easting', 'upper_left_northing',
    'upper_right_easting', 'upper_right_northing',
    'lower_left_easting', 'lower_left_northing',
    'lower_right_easting', 'lower_right_northing'
  ]
  
  if not all(hasattr(nc, attr) for attr in required_attrs):
    logger.debug("Lambert 투영 변환에 필요한 메타데이터가 부족합니다.")
    return None
  
  try:
    lat_1 = float(getattr(nc, 'standard_parallel1'))
    lat_2 = float(getattr(nc, 'standard_parallel2'))
    lat_0 = float(getattr(nc, 'origin_latitude'))
    lon_0 = float(getattr(nc, 'central_meridian'))
    x_0 = float(getattr(nc, 'false_easting', 0.0))
    y_0 = float(getattr(nc, 'false_northing', 0.0))
    
    ellipsoid = None
    if hasattr(nc, 'ellipsoid_name'):
      ellipsoid = getattr(nc, 'ellipsoid_name')
    
    proj_params = {
      'proj': 'lcc',
      'lat_1': lat_1,
      'lat_2': lat_2,
      'lat_0': lat_0,
      'lon_0': lon_0,
      'x_0': x_0,
      'y_0': y_0,
      'units': 'm'
    }
    
    if ellipsoid:
      proj_params['ellps'] = ellipsoid.lower()
    else:
      proj_params['ellps'] = 'GRS80'
    
    lcc_crs = CRS.from_dict(proj_params)
    geographic_crs = CRS.from_epsg(4326)
    transformer = Transformer.from_crs(lcc_crs, geographic_crs, always_xy=True)
    
    corner_names = {
      'SW': ('lower_left_easting', 'lower_left_northing'),
      'NW': ('upper_left_easting', 'upper_left_northing'),
      'NE': ('upper_right_easting', 'upper_right_northing'),
      'SE': ('lower_right_easting', 'lower_right_northing')
    }
    
    corner_points = []
    for name, (x_attr, y_attr) in corner_names.items():
      x_val = float(getattr(nc, x_attr))
      y_val = float(getattr(nc, y_attr))
      lon, lat = transformer.transform(x_val, y_val)
      corner_points.append({
        'name': name,
        'lat': float(lat),
        'lng': float(lon)
      })
    
    lats = [pt['lat'] for pt in corner_points]
    lngs = [pt['lng'] for pt in corner_points]
    
    bounds = {
      'sw': {'lat': min(lats), 'lng': min(lngs)},
      'ne': {'lat': max(lats), 'lng': max(lngs)}
    }
    center = {
      'lat': sum(lats) / len(lats),
      'lng': sum(lngs) / len(lngs)
    }
    
    return {
      'corner_points': corner_points,
      'bounds': bounds,
      'center': center
    }
  
  except Exception as e:
    logger.warning(f"Lambert 투영 좌표 변환 실패: {e}")
    return None


def generate_map_overlay_image(filepath, output_path):
  """
  NetCDF 파일에서 지도 오버레이용 이미지를 생성합니다.
  지도 투영을 사용하여 카카오맵 등에 오버레이 가능한 이미지를 생성합니다.
  
  Args:
    filepath (str): NetCDF 파일 경로
    output_path (str): 저장할 이미지 경로
  
  Returns:
    dict: 이미지 정보 (width, height, file_size 등)
  """
  if not MATPLOTLIB_AVAILABLE or not NETCDF_AVAILABLE:
    logger.warning("이미지 생성을 위한 라이브러리가 없습니다")
    return None
  
  if not GENERATE_IMAGES:
    return None
  
  try:
    with netCDF4.Dataset(filepath, 'r') as nc:
      # 좌표 정보 추출
      lon, lat = extract_coordinates(nc)
      
      # 2D 데이터 변수 찾기
      variables_2d = []
      for var_name, var in nc.variables.items():
        if len(var.dimensions) >= 2 and var_name not in ['lat', 'lon', 'latitude', 'longitude', 'x', 'y']:
          variables_2d.append((var_name, var))
      
      if not variables_2d:
        logger.debug(f"2D 변수를 찾을 수 없습니다: {filepath}")
        return None
      
      # 첫 번째 2D 변수 사용
      var_name, var = variables_2d[0]
      data = var[:]
      
      # NaN 값 처리
      data = np.ma.masked_invalid(data)
      
      # 첫 번째 시간 슬라이스 또는 전체 데이터
      if len(data.shape) == 3:
        data = data[0]  # 첫 번째 시간 슬라이스
      elif len(data.shape) > 3:
        data = data[0, 0]  # 첫 번째 시간과 레벨 슬라이스
      
      # 원본 이미지 크기 결정 (NetCDF dimension 정보 사용)
      # dimension 이름 후보: dim_x, dim_y, x, y 등
      width_pixels = None
      height_pixels = None
      
      # dimension 정보에서 크기 추출 시도
      dim_names = ['dim_x', 'dim_y', 'x', 'y']
      for dim_name in dim_names:
        if dim_name in nc.dimensions:
          if 'x' in dim_name.lower():
            width_pixels = nc.dimensions[dim_name].size
          elif 'y' in dim_name.lower():
            height_pixels = nc.dimensions[dim_name].size
      
      # dimension에서 찾지 못한 경우 데이터 shape 사용
      if width_pixels is None or height_pixels is None:
        # data.shape는 (height, width) 순서
        height_pixels = data.shape[0] if height_pixels is None else height_pixels
        width_pixels = data.shape[1] if width_pixels is None else width_pixels
      
      # 픽셀 크기를 인치로 변환 (figsize는 인치 단위)
      figsize_width = width_pixels / IMAGE_DPI
      figsize_height = height_pixels / IMAGE_DPI
      
      logger.info(f"이미지 크기 설정: {width_pixels}x{height_pixels} 픽셀 (figsize={figsize_width:.2f}x{figsize_height:.2f} 인치)")
      
      # 이미지 생성 (원본 크기 그대로)
      fig, ax = plt.subplots(figsize=(figsize_width, figsize_height), dpi=IMAGE_DPI)
      
      # 좌표 정보가 있는 경우 투영된 플롯 사용
      if lon is not None and lat is not None:
        # 메쉬그리드 생성
        lon_2d, lat_2d = np.meshgrid(lon, lat)
        
        # 투명도가 있는 컬러맵 사용 (카카오맵 오버레이용)
        im = ax.pcolormesh(
          lon_2d, lat_2d, data, 
          cmap='viridis',
          alpha=0.6,  # 반투명하게 설정
          shading='auto'
        )
        
        # x, y 축 범위 설정
        ax.set_xlim(lon.min(), lon.max())
        ax.set_ylim(lat.min(), lat.max())
        
      else:
        # 좌표 정보가 없는 경우 일반 플롯
        im = ax.imshow(
          data, 
          cmap='viridis',
          aspect='auto',
          interpolation='bilinear',
          alpha=0.7
        )
      
      # 모든 축 및 라벨 제거 (순수 이미지만)
      ax.axis('off')
      ax.set_frame_on(False)
      ax.set_xticks([])
      ax.set_yticks([])
      ax.set_xlabel('')
      ax.set_ylabel('')
      ax.set_title('')
      
      # 패딩과 마진 제거
      plt.subplots_adjust(left=0, right=1, top=1, bottom=0)
      
      # 저장 (모든 여백과 레이블 제거)
      plt.savefig(
        output_path, 
        format=IMAGE_FORMAT, 
        dpi=IMAGE_DPI, 
        bbox_inches='tight',
        pad_inches=0,  # 패딩 제거
        facecolor='white',  # 흰색 배경으로 저장
        edgecolor='none',
        transparent=False
      )
      plt.close(fig)
      
      # 파일 크기 확인
      file_size = os.path.getsize(output_path)
      
      # PIL로 이미지 크기 확인
      from PIL import Image
      img = Image.open(output_path)
      width, height = img.size
      img.close()
      
      logger.info(f"지도 오버레이 이미지 생성 성공: {output_path}")
      
      return {
        'width': width,
        'height': height,
        'file_size': file_size,
        'variable_name': var_name,
        'has_coordinates': lon is not None and lat is not None
      }
      
  except Exception as e:
    logger.error(f"이미지 생성 실패: {filepath} - {e}")
    return None


def extract_geojson_from_netcdf(filepath):
  """
  NetCDF 파일에서 GeoJSON 형식의 데이터를 추출합니다.
  이미지 오버레이를 위한 좌표 범위(bounds)를 생성합니다.
  
  Args:
    filepath (str): NetCDF 파일 경로
  
  Returns:
    dict: GeoJSON 형식의 데이터 (Polygon으로 이미지 범위 표현)
  """
  if not NETCDF_AVAILABLE:
    logger.warning("NETCDF4 라이브러리가 없습니다")
    return None
  
  logger.info(f"GeoJSON 추출 시작: {filepath}")
  
  try:
    with netCDF4.Dataset(filepath, 'r') as nc:
      logger.info(f"NetCDF 파일 열기 성공: {filepath}")
      
      lon_min = lon_max = lat_min = lat_max = None
      corner_points = None
      center_override = None
      
      # 1단계: 변수에서 좌표 추출 시도
      lon, lat = extract_coordinates(nc)
      
      if lon is not None and lat is not None:
        logger.info(f"변수에서 좌표 추출 성공 - lon.shape={lon.shape}, lat.shape={lat.shape}")
        
        # 1D 또는 2D 좌표 처리
        try:
          if len(lon.shape) == 1 and len(lat.shape) == 1:
            # 1D 좌표: 그리드 범위 계산
            lon_min = float(np.min(lon))
            lon_max = float(np.max(lon))
            lat_min = float(np.min(lat))
            lat_max = float(np.max(lat))
            logger.info(f"1D 좌표 처리: lon=[{lon_min}, {lon_max}], lat=[{lat_min}, {lat_max}]")
            corner_points = [
              {'name': 'SW', 'lat': lat_min, 'lng': lon_min},
              {'name': 'NW', 'lat': lat_max, 'lng': lon_min},
              {'name': 'NE', 'lat': lat_max, 'lng': lon_max},
              {'name': 'SE', 'lat': lat_min, 'lng': lon_max}
            ]
          elif len(lon.shape) == 2 and len(lat.shape) == 2:
            # 2D 좌표: 전체 범위 계산
            lon_min = float(np.min(lon))
            lon_max = float(np.max(lon))
            lat_min = float(np.min(lat))
            lat_max = float(np.max(lat))
            logger.info(f"2D 좌표 처리: lon=[{lon_min}, {lon_max}], lat=[{lat_min}, {lat_max}]")
            corner_points = [
              {'name': 'SW', 'lat': float(np.min(lat)), 'lng': float(np.min(lon))},
              {'name': 'NW', 'lat': float(np.max(lat)), 'lng': float(np.min(lon))},
              {'name': 'NE', 'lat': float(np.max(lat)), 'lng': float(np.max(lon))},
              {'name': 'SE', 'lat': float(np.min(lat)), 'lng': float(np.max(lon))}
            ]
          else:
            logger.warning(f"⚠️ 지원하지 않는 좌표 형식: lon.shape={lon.shape}, lat.shape={lat.shape}")
        except Exception as e:
          logger.warning(f"⚠️ 좌표 처리 중 오류: {e}")
      
      # 2단계: 변수에서 좌표를 찾지 못한 경우 글로벌 속성에서 추출 시도
      if lon_min is None or lon_max is None or lat_min is None or lat_max is None:
        logger.info("변수 좌표를 사용하지 못해 Lambert 투영 메타데이터 기반 변환 시도")
        lcc_result = transform_lambert_corners_to_latlon(nc)
        if lcc_result:
          lon_min = lcc_result['bounds']['sw']['lng']
          lon_max = lcc_result['bounds']['ne']['lng']
          lat_min = lcc_result['bounds']['sw']['lat']
          lat_max = lcc_result['bounds']['ne']['lat']
          corner_points = lcc_result['corner_points']
          center_override = lcc_result['center']
          logger.info(f"✅ Lambert 투영 변환 성공: lon=[{lon_min}, {lon_max}], lat=[{lat_min}, {lat_max}]")
        else:
          logger.info("Lambert 변환 실패, 글로벌 속성에서 기본 범위 추출 시도")
          bounds = extract_coordinates_from_attributes(nc)
          if bounds:
            lon_min, lon_max, lat_min, lat_max = bounds
            logger.info(f"✅ 글로벌 속성에서 좌표 추출 성공: lon=[{lon_min}, {lon_max}], lat=[{lat_min}, {lat_max}]")
            corner_points = [
              {'name': 'SW', 'lat': lat_min, 'lng': lon_min},
              {'name': 'NW', 'lat': lat_max, 'lng': lon_min},
              {'name': 'NE', 'lat': lat_max, 'lng': lon_max},
              {'name': 'SE', 'lat': lat_min, 'lng': lon_max}
            ]
          else:
            logger.warning(f"⚠️ 좌표 정보를 찾을 수 없습니다: {filepath}")
            return None
      
      logger.info(f"✅ 좌표 범위 추출 완료: lon=[{lon_min}, {lon_max}], lat=[{lat_min}, {lat_max}]")
      
      if not corner_points:
        corner_points = [
          {'name': 'SW', 'lat': lat_min, 'lng': lon_min},
          {'name': 'NW', 'lat': lat_max, 'lng': lon_min},
          {'name': 'NE', 'lat': lat_max, 'lng': lon_max},
          {'name': 'SE', 'lat': lat_min, 'lng': lon_max}
        ]
      
      polygon_coords = [[pt['lng'], pt['lat']] for pt in corner_points]
      polygon_coords.append(polygon_coords[0])
      
      center_lat = center_override['lat'] if center_override else (lat_min + lat_max) / 2
      center_lng = center_override['lng'] if center_override else (lon_min + lon_max) / 2
      
      # GeoJSON 형식으로 반환 (Polygon)
      geojson = {
        "type": "Feature",
        "geometry": {
          "type": "Polygon",
          "coordinates": [polygon_coords]  # Polygon은 외부 링 배열
        },
        "properties": {
          "bounds": {
            "sw": {"lat": lat_min, "lng": lon_min},
            "ne": {"lat": lat_max, "lng": lon_max}
          },
          "center": {
            "lat": center_lat,
            "lng": center_lng
          },
          "corner_points": corner_points
        }
      }
      
      logger.info(f"✅ GeoJSON 생성 완료: bounds={geojson['properties']['bounds']}, center={geojson['properties']['center']}")
      return geojson
  
  except Exception as e:
    logger.error(f"❌ GeoJSON 추출 실패: {filepath} - {e}")
    import traceback
    logger.error(f"GeoJSON 추출 실패 스택: {traceback.format_exc()}")
    return None


def save_image_to_database(connection, file_id, image_path, image_info):
  """
  생성된 이미지 정보를 데이터베이스에 저장합니다.
  
  Args:
    connection: 데이터베이스 연결 객체
    file_id (int): 파일 ID
    image_path (str): 이미지 파일 경로
    image_info (dict): 이미지 정보
  
  Returns:
    int: 저장된 이미지 ID
  """
  try:
    cursor = connection.cursor()
    
    query = """
      INSERT INTO netcdf_images (
        file_id, image_path, image_type, variable_name,
        width, height, file_size, description
      ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
    """
    
    description = "카카오맵 오버레이용" if image_info.get('has_coordinates') else "일반 미리보기"
    
    values = (
      file_id,
      image_path,
      'map_overlay' if image_info.get('has_coordinates') else 'preview',
      image_info.get('variable_name'),
      image_info.get('width'),
      image_info.get('height'),
      image_info.get('file_size'),
      description
    )
    
    cursor.execute(query, values)
    connection.commit()
    image_id = cursor.lastrowid
    cursor.close()
    
    logger.info(f"이미지 정보 저장 성공: image_id={image_id}")
    return image_id
    
  except Error as e:
    logger.error(f"이미지 정보 저장 실패: {e}")
    return None


def connect_database():
  """
  데이터베이스에 연결합니다.
  
  Returns:
    mysql.connector.MySQLConnection: 데이터베이스 연결 객체
  
  Raises:
    Error: 데이터베이스 연결 실패
  """
  try:
    connection = mysql.connector.connect(**DB_CONFIG)
    logger.info("데이터베이스 연결 성공")
    return connection
  except Error as e:
    logger.error(f"데이터베이스 연결 실패: {e}")
    raise


def insert_file_data(connection, filepath):
  """
  파일 정보를 데이터베이스에 삽입합니다.
  
  Args:
    connection: 데이터베이스 연결 객체
    filepath (str): 파일 경로
  
  Returns:
    tuple: (성공 여부, 메시지)
  """
  try:
    # 파일명에서 정보 추출
    filename = Path(filepath).name
    data = parse_filename(filename)
    
    # NetCDF 파일에서 메타데이터 추출
    metadata = extract_netcdf_metadata(filepath)
    
    cursor = connection.cursor()
    
    # 컬럼 존재 여부 확인 (메타데이터 컬럼)
    cursor.execute("SHOW COLUMNS FROM netcdf_files LIKE 'file_size'")
    has_metadata_columns = cursor.fetchone() is not None
    
    if has_metadata_columns:
      # 메타데이터 컬럼이 있는 경우
      query = """
        INSERT INTO netcdf_files (
          filename, filepath, satellite, sensor, data_level, 
          variable_id, region_code, region_name, 
          observation_datetime, observation_date, observation_time,
          file_size, variables, dimensions, global_attributes,
          variable_count, dimension_count, has_coordinates
        ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
      """
      
      values = (
        data['filename'],
        filepath,
        data['satellite'],
        data['sensor'],
        data['data_level'],
        data['variable_id'],
        data['region_code'],
        data['region_name'],
        data['observation_datetime'],
        data['observation_date'],
        data['observation_time'],
        metadata['file_size'],
        json.dumps(metadata['variables']) if metadata['variables'] else None,
        json.dumps(metadata['dimensions']) if metadata['dimensions'] else None,
        json.dumps(metadata['global_attributes']) if metadata['global_attributes'] else None,
        metadata['variable_count'],
        metadata['dimension_count'],
        metadata['has_coordinates']
      )
    else:
      # 메타데이터 컬럼이 없는 경우 (기존 방식)
      query = """
        INSERT INTO netcdf_files (
          filename, filepath, satellite, sensor, data_level, 
          variable_id, region_code, region_name, 
          observation_datetime, observation_date, observation_time
        ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
      """
      
      values = (
        data['filename'],
        filepath,
        data['satellite'],
        data['sensor'],
        data['data_level'],
        data['variable_id'],
        data['region_code'],
        data['region_name'],
        data['observation_datetime'],
        data['observation_date'],
        data['observation_time']
      )
    
    cursor.execute(query, values)
    connection.commit()
    file_id = cursor.lastrowid
    cursor.close()
    
    logger.info(f"파일 삽입 성공: {filename} (변수: {metadata['variable_count']}개, file_id: {file_id})")
    
    # 이미지 생성 및 저장
    if file_id and GENERATE_IMAGES and MATPLOTLIB_AVAILABLE:
      try:
        # 이미지 저장 디렉토리 생성 (static 폴더 사용)
        images_base_dir = Path("static/generated_images")
        images_base_dir.mkdir(parents=True, exist_ok=True)
        
        # 파일별 이미지 디렉토리 생성
        file_image_dir = images_base_dir / str(file_id)
        file_image_dir.mkdir(exist_ok=True)
        
        # 이미지 경로 설정
        image_filename = f"{Path(filename).stem}.{IMAGE_FORMAT}"
        image_path = str(file_image_dir / image_filename)
        
        # 이미지 생성 (지도 오버레이용)
        image_info = generate_map_overlay_image(filepath, image_path)
        
        # GeoJSON 데이터도 추출
        geojson_data = extract_geojson_from_netcdf(filepath)
        
        if image_info:
          # 이미지 정보를 데이터베이스에 저장
          cursor = connection.cursor()
          
          # 이미지 테이블 존재 여부 확인
          cursor.execute("SHOW TABLES LIKE 'netcdf_images'")
          has_images_table = cursor.fetchone() is not None
          
          if has_images_table:
            # 이미지 정보 저장
            image_id = save_image_to_database(connection, file_id, image_path, image_info)
            
            # GeoJSON 데이터가 있으면 description에 추가
            if geojson_data and image_id:
              try:
                geojson_str = json.dumps(geojson_data, ensure_ascii=False)
                logger.info(f"GeoJSON 저장 시도 - image_id: {image_id}, GeoJSON 길이: {len(geojson_str)}")
                
                # TEXT 타입이므로 충분히 큰 값 저장 가능 (최대 65535자)
                # 하지만 안전을 위해 10000자로 제한
                geojson_to_save = geojson_str[:10000] if len(geojson_str) > 10000 else geojson_str
                
                cursor.execute(
                  "UPDATE netcdf_images SET description = %s WHERE id = %s",
                  (geojson_to_save, image_id)
                )
                connection.commit()
                logger.info(f"GeoJSON 저장 성공 - image_id: {image_id}")
              except Exception as e:
                logger.error(f"GeoJSON 저장 실패: {e}, 오류 타입: {type(e).__name__}")
                import traceback
                logger.error(f"GeoJSON 저장 실패 스택: {traceback.format_exc()}")
            else:
              if not geojson_data:
                logger.warning(f"GeoJSON 데이터가 없음 - image_id: {image_id}")
              if not image_id:
                logger.warning(f"image_id가 없음")
            
            # 파일 테이블의 has_preview 업데이트
            cursor.execute(
              "UPDATE netcdf_files SET has_preview = TRUE, preview_count = 1 WHERE id = %s",
              (file_id,)
            )
            connection.commit()
            cursor.close()
            
            logger.info(f"이미지 생성 및 저장 완료: {image_path}")
          else:
            cursor.close()
            logger.warning("netcdf_images 테이블이 존재하지 않습니다. 이미지 정보를 저장할 수 없습니다.")
        
      except Exception as e:
        logger.error(f"이미지 생성 중 오류: {e}")
        # 이미지 생성 실패해도 파일 삽입은 성공으로 간주
    
    return (True, f"파일 삽입 성공: {filename}")
    
  except ValueError as e:
    logger.error(f"파일 파싱 오류: {e}")
    return (False, f"파일 파싱 오류: {e}")
  except Error as e:
    logger.error(f"데이터베이스 삽입 오류: {e}")
    return (False, f"데이터베이스 삽입 오류: {e}")
  except Exception as e:
    logger.error(f"예상치 못한 오류: {e}")
    return (False, f"예상치 못한 오류: {e}")


def check_file_exists(connection, filepath):
  """
  파일이 이미 데이터베이스에 존재하는지 확인합니다.
  
  Args:
    connection: 데이터베이스 연결 객체
    filepath (str): 파일 경로
  
  Returns:
    bool: 파일이 존재하면 True
  """
  try:
    cursor = connection.cursor()
    query = "SELECT COUNT(*) FROM netcdf_files WHERE filepath = %s"
    cursor.execute(query, (filepath,))
    count = cursor.fetchone()[0]
    cursor.close()
    return count > 0
  except Error as e:
    logger.error(f"파일 존재 확인 오류: {e}")
    return False


def scan_directory(base_directory):
  """
  디렉토리를 스캔하여 .nc 파일 목록을 반환합니다.
  
  Args:
    base_directory (str): 스캔할 기본 디렉토리
  
  Returns:
    list: .nc 파일 경로 리스트
  """
  nc_files = []
  directory = Path(base_directory)
  
  if not directory.exists():
    logger.error(f"디렉토리가 존재하지 않습니다: {base_directory}")
    return nc_files
  
  # 모든 .nc 파일 찾기 (하위 디렉토리 포함)
  for nc_file in directory.rglob('*.nc'):
    nc_files.append(str(nc_file))
  
  return sorted(nc_files)


def process_directory(directory_path):
  """
  디렉토리의 모든 파일을 처리하여 데이터베이스에 삽입합니다.
  
  Args:
    directory_path (str): 처리할 디렉토리 경로
  
  Returns:
    dict: 처리 결과 (성공/실패/이미존재)
  """
  results = {
    'success': 0,
    'failed': 0,
    'exists': 0,
    'errors': []
  }
  
  try:
    connection = connect_database()
    
    # 디렉토리 스캔
    nc_files = scan_directory(directory_path)
    
    if not nc_files:
      logger.warning(f"디렉토리에 .nc 파일이 없습니다: {directory_path}")
      connection.close()
      return results
    
    logger.info(f"총 {len(nc_files)}개의 파일을 처리합니다")
    
    # 각 파일 처리
    for filepath in nc_files:
      try:
        # 중복 체크
        if check_file_exists(connection, filepath):
          logger.info(f"파일이 이미 존재합니다: {filepath}")
          results['exists'] += 1
          continue
        
        # 파일 삽입
        success, message = insert_file_data(connection, filepath)
        
        if success:
          results['success'] += 1
        else:
          results['failed'] += 1
          results['errors'].append(message)
          
      except Exception as e:
        logger.error(f"파일 처리 중 오류 발생: {filepath} - {e}")
        results['failed'] += 1
        results['errors'].append(str(e))
    
    connection.close()
    logger.info(f"처리 완료: 성공={results['success']}, 실패={results['failed']}, 이미존재={results['exists']}")
    
  except Error as e:
    logger.error(f"데이터베이스 오류: {e}")
    results['errors'].append(str(e))
  
  return results


if __name__ == "__main__":
  # 테스트 실행
    directory_path = "/Users/eunbumkim/Documents/practice/data/NetCDF"
    results = process_directory(directory_path)
    print(f"처리 결과: {results}")

'''
'["image_pixel_values"]'
{
  "dim_y": {"size": 1578, "isunlimited": false}, 
  "dim_x": {"size": 1276, "isunlimited": false}
}

'
  {"dim_y": {"size": 1578, "isunlimited": false}, 
  "dim_x": {"size": 1276, "isunlimited": false}}
'

'{
  "projection_type": "lambert_conformal_conic", 
  "standard_parallel1": "30.0", 
  "standard_parallel2": "60.0", 
  "origin_latitude": "38.0", 
  "central_meridian": "126.0", 
  "false_easting": "0.0", 
  "false_northing": "0.0", 
  "pixel_size": "500.0", 
  "upper_left_easting": "-123750.0", 
  "upper_left_northing": "127250.0", 
  "upper_right_easting": "513750.0", 
  "upper_right_northing": "127250.0", 
  "lower_left_easting": "-123750.0", 
  "lower_left_northing": "-661250.0", 
  "lower_right_easting": "513750.0", 
  "lower_right_northing": "-661250.0", 
  "_CoordinateAxisTypes": "0.0", 
  "_CoordinateTransformType": "0.0", 
  "file_name": "gk2a_ami_le1b_vi006_ko005lc_skorea_202510201640.nc", 
  "origianl_sourece_file": "gk2a_ami_le1b_vi006_ko005lc_202510201640.nc", 
  "channel_center_wavelength": "0.64", 
  "channel_spatial_resolution": "0.5", 
  "data_processing_center": "NMSC", 
  "data_processing_mode": "operation", 
  "file_format_version": "1.0.0_20181120", 
  "instrument_name": "AMI", 
  "satellite_name": "GK-2A"
}'


'269', 'gk2aamile1bsw038ko020lc202510171554.nc', '/Users/eunbumkim/Documents/practice/data/NetCDF/gk2aamile1bsw038ko020lc202510171554.nc', 'gk2a', 'ami', 'le1b', 'sw038', 'ko020', 'lc', '2025-10-17 15:54:00', '2025-10-17', '15:54:00', '2025-10-28 06:34:48', '1632407', NULL, NULL, '[\"image_pixel_values\"]', '{\"dim_y\": {\"size\": 900, \"isunlimited\": false}, \"dim_x\": {\"size\": 900, \"isunlimited\": false}}', '{\"projection_type\": \"lambert_conformal_conic\", \"standard_parallel1\": \"30.0\", \"standard_parallel2\": \"60.0\", \"origin_latitude\": \"38.0\", \"central_meridian\": \"126.0\", \"false_easting\": \"0.0\", \"false_northing\": \"0.0\", \"pixel_size\": \"2000.0\", \"upper_left_easting\": \"-899000.0\", \"upper_left_northing\": \"899000.0\", \"upper_right_easting\": \"899000.0\", \"upper_right_northing\": \"899000.0\", \"lower_left_easting\": \"-899000.0\", \"lower_left_northing\": \"-899000.0\", \"lower_right_easting\": \"899000.0\", \"lower_right_northing\": \"-899000.0\", \"_CoordinateTransformType\": \"0.0\", \"_CoordinateAxisTypes\": \"0.0\", \"file_name\": \"gk2a_ami_le1b_sw038_ko020lc_202510171554.nc\", \"origianl_sourece_file\": \"gk2a_ami_le1b_sw038_ela020ge_202510171554.nc\", \"channel_center_wavelength\": \"3.8\", \"channel_spatial_resolution\": \"2.0\", \"data_processing_center\": \"NMSC\", \"data_processing_mode\": \"operation\", \"file_format_version\": \"1.0.0_20181120\", \"instrument_name\": \"AMI\", \"satellite_name\": \"GK-2A\"}', '1', '2', '0', '2025-10-28 06:34:49', '1', '1'

'''
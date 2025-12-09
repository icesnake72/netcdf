#!/usr/bin/env python3
"""
NetCDF 데이터베이스 설정 파일
"""

# 데이터베이스 설정
DB_CONFIG = {
  'host': 'localhost',
  'user': 'root',
  'password': '1234',
  'database': 'netcdf',
  'charset': 'utf8mb4',
  'collation': 'utf8mb4_unicode_ci'
}

# 폴더 설정
BASE_DIRECTORY = "/Users/eunbumkim/Documents/practice/data/NetCDF"

# 스케줄 설정 (24시간 형식)
SCHEDULE_HOURS = [9, 21]  # 오전 9시, 저녁 9시

# 로그 설정
LOG_FILE = "netcdf_scheduler.log"

# 이미지 저장 설정
IMAGES_DIRECTORY = "static/generated_images"  # 이미지 저장 디렉토리
IMAGE_FORMAT = "png"  # 이미지 포맷 (png, jpg 등)
IMAGE_DPI = 150  # 이미지 해상도
GENERATE_IMAGES = True  # 이미지 생성 여부


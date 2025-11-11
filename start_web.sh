#!/bin/bash
# NetCDF 웹 인터페이스 실행 스크립트

# 가상환경 활성화 (있는 경우)
if [ -d "venv" ]; then
  source venv/bin/activate
fi

# 웹 인터페이스 실행
python3 netcdf_web.py


# models/netcdf_model.py
from typing import Optional, Tuple, Dict, Any
from pathlib import Path
import numpy as np
import logging

from .db import get_connection

# NetCDF
try:
    import netCDF4
    NETCDF_AVAILABLE = True
except ImportError:
    NETCDF_AVAILABLE = False

logger = logging.getLogger(__name__)


def get_netcdf_file_metadata(file_id: int) -> Optional[Dict[str, Any]]:
    """
    netcdf_files 테이블에서 파일 메타데이터 조회
    """
    conn = get_connection()
    try:
        cursor = conn.cursor(dictionary=True)
        cursor.execute(
            """
            SELECT
              id, filename, filepath,
              lat_min, lat_max, lon_min, lon_max,
              variable_id, satellite, sensor, data_level,
              observation_datetime
            FROM netcdf_files
            WHERE id = %s
            """,
            (file_id,)
        )
        row = cursor.fetchone()
        cursor.close()
        if not row:
            return None
        return row
    finally:
        conn.close()


def load_grid_from_netcdf(filepath: str) -> Tuple[np.ndarray, float, float]:
    """
    NetCDF 파일에서 2D grid 데이터를 읽어오고 (height, width) 배열과 min/max 반환

    - 기본 정책:
      1) 2D 이상 변수 중 lat/lon 같은 좌표 변수 제외
      2) 가장 먼저 찾은 변수 사용
    """
    if not NETCDF_AVAILABLE:
        raise RuntimeError("netCDF4 라이브러리가 설치되어 있지 않습니다.")

    ds = netCDF4.Dataset(filepath, 'r')
    try:
        candidate = None
        for name, var in ds.variables.items():
            # 좌표 변수 이름들 제외
            if name.lower() in ['lat', 'latitude', 'lon', 'longitude', 'x', 'y']:
                continue
            if len(var.dimensions) >= 2:
                candidate = var
                var_name = name
                break

        if candidate is None:
            raise RuntimeError("2D 데이터 변수를 찾을 수 없습니다.")

        data = candidate[:]

        # 시간/레벨 차원 있는 경우 첫 슬라이스 사용
        if data.ndim == 3:
            data = data[0]
        elif data.ndim > 3:
            data = data[0, 0]

        data = np.array(data, dtype=float)
        data = np.ma.masked_invalid(data)

        vmin = float(data.min())
        vmax = float(data.max())

        if vmin == vmax:
            vmax = vmin + 1.0

        # 정규화(0~1)까지 서버에서 해둔다 (프론트 색상 계산 편의)
        norm = (data - vmin) / (vmax - vmin)
        norm = np.clip(norm, 0.0, 1.0)

        logger.info(
            f"Loaded grid from {filepath} var={var_name}, shape={norm.shape}, vmin={vmin}, vmax={vmax}"
        )

        return norm, vmin, vmax

    finally:
        ds.close()
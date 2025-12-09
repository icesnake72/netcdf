#!/usr/bin/env python3
"""
데이터베이스의 부정확한 좌표를 Lambert 투영 변환으로 정확하게 업데이트하는 스크립트
"""

import mysql.connector
from config import DB_CONFIG
import netCDF4
import logging
from netcdf_database import transform_lambert_corners_to_latlon

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

def update_file_coordinates():
    """
    모든 NetCDF 파일의 좌표를 Lambert 투영 변환으로 정확하게 업데이트
    """
    conn = mysql.connector.connect(**DB_CONFIG)
    cursor = conn.cursor(dictionary=True)

    # 업데이트가 필요한 파일 조회
    query = """
        SELECT id, filename, filepath, lat_min, lat_max, lon_min, lon_max
        FROM netcdf_files
        WHERE filepath IS NOT NULL
    """

    cursor.execute(query)
    files = cursor.fetchall()

    logger.info(f"총 {len(files)}개의 파일을 처리합니다.")

    updated_count = 0
    error_count = 0

    for file_info in files:
        file_id = file_info['id']
        filepath = file_info['filepath']
        filename = file_info['filename']

        try:
            # NetCDF 파일 열기
            with netCDF4.Dataset(filepath, 'r') as nc:
                # Lambert 투영 변환
                lcc_result = transform_lambert_corners_to_latlon(nc)

                if lcc_result:
                    lon_min = lcc_result['bounds']['sw']['lng']
                    lon_max = lcc_result['bounds']['ne']['lng']
                    lat_min = lcc_result['bounds']['sw']['lat']
                    lat_max = lcc_result['bounds']['ne']['lat']

                    # 데이터베이스 업데이트
                    update_query = """
                        UPDATE netcdf_files
                        SET lat_min = %s, lat_max = %s, lon_min = %s, lon_max = %s
                        WHERE id = %s
                    """

                    cursor.execute(update_query, (lat_min, lat_max, lon_min, lon_max, file_id))
                    conn.commit()

                    logger.info(f"✅ [{file_id}] {filename}")
                    logger.info(f"   업데이트: lon=[{lon_min:.4f}, {lon_max:.4f}], lat=[{lat_min:.4f}, {lat_max:.4f}]")
                    updated_count += 1
                else:
                    logger.warning(f"⚠️  [{file_id}] {filename} - Lambert 변환 실패")
                    error_count += 1

        except Exception as e:
            logger.error(f"❌ [{file_id}] {filename} - 오류: {e}")
            error_count += 1

    cursor.close()
    conn.close()

    logger.info("=" * 80)
    logger.info(f"처리 완료: 업데이트={updated_count}, 오류={error_count}")
    logger.info("=" * 80)

if __name__ == "__main__":
    update_file_coordinates()

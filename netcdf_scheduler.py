#!/usr/bin/env python3
"""
NetCDF 파일 스케줄러
하루 2회 (오전 9시, 저녁 9시) 자동으로 폴더를 스캔하여 데이터를 입력합니다.
"""

import schedule
import time
import logging
from datetime import datetime
from netcdf_database import process_directory
from config import BASE_DIRECTORY, SCHEDULE_HOURS, LOG_FILE

# 로깅 설정
logging.basicConfig(
  level=logging.INFO,
  format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
  handlers=[
    logging.FileHandler(LOG_FILE, encoding='utf-8'),
    logging.StreamHandler()
  ]
)
logger = logging.getLogger(__name__)


def run_scheduled_job():
  """
  스케줄된 작업을 실행합니다.
  """
  logger.info("=" * 80)
  logger.info(f"스케줄된 작업 시작: {datetime.now()}")
  logger.info("=" * 80)
  
  try:
    results = process_directory(BASE_DIRECTORY)
    
    logger.info("=" * 80)
    logger.info(f"작업 완료: 성공={results['success']}, 실패={results['failed']}, 이미존재={results['exists']}")
    logger.info("=" * 80)
    
    if results['errors']:
      logger.warning(f"오류 발생: {len(results['errors'])}개")
      for error in results['errors']:
        logger.warning(f"  - {error}")
    
  except Exception as e:
    logger.error(f"작업 실행 중 오류 발생: {e}")
    logger.exception("상세 오류 정보:")
  finally:
    logger.info("")


def setup_schedule():
  """
  스케줄을 설정합니다.
  """
  for hour in SCHEDULE_HOURS:
    schedule.every().day.at(f"{hour:02d}:00").do(run_scheduled_job)
    logger.info(f"스케줄 등록: 매일 {hour:02d}:00")


def main():
  """
  메인 함수
  """
  logger.info("NetCDF 파일 스케줄러를 시작합니다")
  logger.info(f"기본 디렉토리: {BASE_DIRECTORY}")
  logger.info(f"스케줄 시간: {SCHEDULE_HOURS}")
  logger.info("")
  
  # 스케줄 설정
  setup_schedule()
  
  # 현재 시간 표시
  logger.info(f"현재 시간: {datetime.now()}")
  logger.info("스케줄러가 실행 중입니다. Ctrl+C를 눌러 종료합니다.")
  logger.info("")
  
  # 스케줄 반복 실행
  try:
    while True:
      schedule.run_pending()
      time.sleep(60)  # 1분마다 체크
      
  except KeyboardInterrupt:
    logger.info("스케줄러를 종료합니다")
  except Exception as e:
    logger.error(f"예상치 못한 오류 발생: {e}")
    logger.exception("상세 오류 정보:")
    raise


if __name__ == "__main__":
  main()


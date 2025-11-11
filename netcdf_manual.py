#!/usr/bin/env python3
"""
NetCDF 파일 수동 처리 인터페이스
특정 폴더를 선택하여 데이터를 수동으로 입력할 수 있습니다.
"""

import sys
import argparse
from pathlib import Path
from netcdf_database import process_directory
import logging

# 로깅 설정
logging.basicConfig(
  level=logging.INFO,
  format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


def main():
  """
  메인 함수
  """
  parser = argparse.ArgumentParser(
    description='NetCDF 파일을 데이터베이스에 수동으로 입력합니다',
    formatter_class=argparse.RawDescriptionHelpFormatter,
    epilog="""
예제:
  # 기본 디렉토리 처리
  python netcdf_manual.py
  
  # 특정 디렉토리 처리
  python netcdf_manual.py -d /path/to/directory
  
  # 여러 디렉토리 처리
  python netcdf_manual.py -d /path/dir1 -d /path/dir2
    """
  )
  
  parser.add_argument(
    '-d', '--directory',
    action='append',
    default=[],
    required=True,
    help='처리할 디렉토리 경로 (여러 번 지정 가능)'
  )
  
  parser.add_argument(
    '--dry-run',
    action='store_true',
    help='실제로 데이터베이스에 삽입하지 않고 파일만 스캔합니다'
  )
  
  args = parser.parse_args()
  
  # 디렉토리 확인
  directories = args.directory if args.directory else []
  
  if not directories:
    logger.error("디렉토리를 지정해주세요. -d 옵션을 사용하세요")
    parser.print_help()
    sys.exit(1)
  
  # 각 디렉토리 처리
  total_results = {
    'success': 0,
    'failed': 0,
    'exists': 0,
    'errors': []
  }
  
  for directory in directories:
    # 디렉토리 존재 확인
    dir_path = Path(directory)
    if not dir_path.exists():
      logger.error(f"디렉토리가 존재하지 않습니다: {directory}")
      total_results['failed'] += 1
      total_results['errors'].append(f"디렉토리 없음: {directory}")
      continue
    
    if not dir_path.is_dir():
      logger.error(f"디렉토리가 아닙니다: {directory}")
      total_results['failed'] += 1
      total_results['errors'].append(f"디렉토리가 아님: {directory}")
      continue
    
    logger.info("")
    logger.info("=" * 80)
    logger.info(f"디렉토리 처리 중: {directory}")
    logger.info("=" * 80)
    
    if args.dry_run:
      logger.info("DRY RUN 모드: 실제로 데이터베이스에 삽입하지 않습니다")
    else:
      try:
        results = process_directory(directory)
        
        total_results['success'] += results['success']
        total_results['failed'] += results['failed']
        total_results['exists'] += results['exists']
        total_results['errors'].extend(results['errors'])
        
        logger.info(f"처리 완료: 성공={results['success']}, 실패={results['failed']}, 이미존재={results['exists']}")
        
      except Exception as e:
        logger.error(f"디렉토리 처리 중 오류 발생: {e}")
        total_results['failed'] += 1
        total_results['errors'].append(str(e))
  
  # 전체 결과 출력
  logger.info("")
  logger.info("=" * 80)
  logger.info("전체 처리 결과")
  logger.info("=" * 80)
  logger.info(f"성공: {total_results['success']}")
  logger.info(f"실패: {total_results['failed']}")
  logger.info(f"이미 존재: {total_results['exists']}")
  
  if total_results['errors']:
    logger.info("")
    logger.info("오류 목록:")
    for error in total_results['errors']:
      logger.info(f"  - {error}")


if __name__ == "__main__":
  main()


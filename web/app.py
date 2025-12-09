# app.py
from flask import Flask, render_template
from controllers.netcdf_controller import bp as netcdf_bp
from models.db import get_connection

def create_app():
    app = Flask(__name__)
    app.register_blueprint(netcdf_bp)

    @app.route('/')
    def index():
        """
        메인 페이지 - 모든 NetCDF 파일을 카드 형식으로 표시
        """
        conn = get_connection()
        try:
            cursor = conn.cursor(dictionary=True)

            # NetCDF 파일 목록과 이미지 정보를 JOIN해서 가져오기
            query = """
                SELECT
                    nf.id,
                    nf.filename,
                    nf.satellite,
                    nf.sensor,
                    nf.data_level,
                    nf.observation_datetime,
                    nf.lat_min,
                    nf.lat_max,
                    nf.lon_min,
                    nf.lon_max,
                    ni.image_path
                FROM netcdf_files nf
                LEFT JOIN netcdf_images ni ON nf.id = ni.file_id
                ORDER BY nf.observation_datetime DESC
                LIMIT 100
            """

            cursor.execute(query)
            files = cursor.fetchall()
            cursor.close()

            return render_template('index.html', files=files)

        except Exception as e:
            print(f"데이터베이스 조회 오류: {e}")
            return render_template('index.html', files=[], error=str(e))
        finally:
            conn.close()

    return app


if __name__ == '__main__':
    app = create_app()
    app.run(debug=True)
import requests

url = "https://raw.githubusercontent.com/southkorea/southkorea-maps/master/kostat/2013/json/skorea_municipalities_geo_simple.json"

response = requests.get(url)

with open("skorea_geo.json", "wb") as f:
    f.write(response.content)

print("skorea_geo.shp 파일 다운로드 완료")
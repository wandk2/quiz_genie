import sys
import os

print("--- 범인 색출 시작 ---")

try:
    import youtube_transcript_api
    print(f"1. 현재 로딩된 파일의 위치: {youtube_transcript_api.__file__}")
    
    if "site-packages" in youtube_transcript_api.__file__:
        print("✅ 결과: 정상입니다. (라이브러리 폴더에서 가져옴)")
    else:
        print("❌ 결과: 범인 발견! 이 파일을 지우세요!")
        print(f"👉 삭제해야 할 파일 경로: {youtube_transcript_api.__file__}")

except ImportError:
    print("라이브러리가 아예 설치되지 않았습니다.")
except Exception as e:
    print(f"에러 발생: {e}")

print("----------------------")
import google.generativeai as genai
import os
from dotenv import load_dotenv

# 1. API 키 불러오기
load_dotenv()
api_key = os.getenv("GEMINI_API_KEY")
genai.configure(api_key=api_key)

print("--- 내 API 키로 사용 가능한 모델 목록 ---")

try:
    # 구글에게 사용 가능한 모델 목록을 달라고 요청
    for m in genai.list_models():
        # 그 중에서 '대화(generateContent)'가 가능한 모델만 출력
        if 'generateContent' in m.supported_generation_methods:
            print(m.name)
            
    print("---------------------------------------")
    
except Exception as e:
    print(f"목록을 가져오는 중 에러 발생: {e}")
"""급식 요청·배출·식사 기록 (WBS 4.4~4.6, API 6~8, 13~15).

- rules.py: 거절 규칙, 오늘 준 양, 40분 닫기
- service.py: 기록·요약 응답 모양
- routes_device.py: 급식기가 부르는 API (요청, 배출 보고, 식사 보고)
- routes_user.py: 보호자 웹이 부르는 API (목록, 한 건, 하루 요약)
"""

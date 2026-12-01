"""
config.py
MARK STRIKE 게임 전역 설정 및 밸런스 상수 모듈 (Single Source of Truth).
화면 해상도, 플레이어 기동 수치, 수리검 물리, 산데비스탄 불릿타임 및 시네마틱·타격감 연출 수치를 한곳에서 관리합니다.
"""

# ==========================================
# 1. 화면 및 프레임워크 설정
# ==========================================
CANVAS_WIDTH: int = 1920
CANVAS_HEIGHT: int = 1080
TARGET_FPS: int = 120
PIXEL_SCALE: float = 1.5                # 전 캐릭터·프롭 통일 도트 밀도 배율 (1.5x)

# ==========================================
# 2. 플레이어(Player) 기동 및 애니메이션 설정
# ==========================================
PLAYER_RADIUS: float = 16.0
PLAYER_MAX_HP: float = 1.0              # 플레이어 최대 체력 (1피격 즉사)
PLAYER_MOVE_SPEED: float = 460.0        # 기본 8방향 이동 속도 (px/s)
PLAYER_MAX_AMMO: int = 3                # 최대 수리검 소지 탄창 수

# 플레이어 스프라이트 애니메이션 타이밍
PLAYER_IDLE_ANIM_FPS: float = 6.0       # 대기 애니메이션 FPS
PLAYER_RUN_ANIM_FPS: float = 14.0       # 나루토 질주 애니메이션 FPS
PLAYER_THROW_ANIM_DURATION: float = 0.24 # 투척 모션 지속 시간 (초)

# 구르기(Roll) 파라미터 (I-Frame 없음, 순간 가속 기동)
PLAYER_ROLL_SPEED: float = 950.0        # 구르기 순간 속도 (px/s)
PLAYER_ROLL_DURATION: float = 0.18      # 구르기 지속 시간 (초)
PLAYER_ROLL_COOLDOWN: float = 0.35      # 구르기 재사용 대기시간 (초)

# 일섬 돌진(Dash) & 스마트 에임 어시스트 파라미터
PLAYER_DASH_SPEED: float = 3600.0       # 일섬 기본 이동 속도 (px/s, 불릿타임 0.1x 적용 시 약 1.11초)
PLAYER_DASH_DISTANCE: float = 250.0     # 일섬 관통 고정 거리 (px, 방 구조 맞춤)
PLAYER_DASH_BURST_START: float = 2.10   # 돌진 초반 가속 배율 (강렬한 초반 급발진)
PLAYER_DASH_BURST_END: float = 0.35     # 돌진 후반 감속 배율
PLAYER_AIM_ASSIST_RADIUS: float = 90.0  # 스마트 에임 어시스트 자석 유도 반경 (px)

# ==========================================
# 3. 혼령 수리검(Shuriken) 설정
# ==========================================
SHURIKEN_RADIUS: float = 8.0
SHURIKEN_FLY_SPEED: float = 2000.0      # 비행 속도 (px/s, 불릿타임 중에도 실시간 속도 유지)
SHURIKEN_RETURN_SPEED: float = 1600.0   # 플레이어 추적 복귀 속도 (px/s)
SHURIKEN_MAX_BOUNCE: int = 3            # 최대 반사 횟수 후 복귀
SHURIKEN_HIT_DAMAGE: float = 10.0       # 수리검 기본 투사체 적중 피해 (표식 부여용)
SHURIKEN_BULLET_TIME_MULT: float = 0.30 # 불릿타임 중 수리검 비행 시간 배율 (과도한 즉흥 연쇄 억제)

# ==========================================
# 4. 적(Enemy) 베이스 및 아키타입 설정
# ==========================================
ENEMY_BASE_RADIUS: float = 20.0
ENEMY_BASE_MAX_HP: float = 100.0
ENEMY_BASE_TURN_RATE: float = 2.0       # 시선 회전 속도 제한 (rad/s)

# 4.1 방패병(Shielder)
SHIELDER_RADIUS: float = 24.0           # 거구 탱커 히트박스 반경 (px)
SHIELDER_MAX_HP: float = 140.0          # 방패병 최대 체력
SHIELDER_MOVE_SPEED: float = 115.0      # 플레이어 추적 전진 속도 (px/s)
SHIELDER_TURN_RATE: float = 2.0         # 방패 회전 속도 (rad/s)
SHIELDER_ATTACK_RANGE: float = 72.0     # 근접 방패 강타 개시 사거리 (px)
SHIELDER_WINDUP_DURATION: float = 0.26  # 방패 강타 예비 동작 시간 (초)
SHIELDER_BASH_DURATION: float = 0.14    # 방패 강타 돌진 지속 시간 (초)
SHIELDER_ATTACK_COOLDOWN: float = 1.1   # 방패 강타 후 쿨다운 (초)
SHIELDER_ATTACK_DAMAGE: float = 20.0    # 방패 강타 피해량

# 4.2 원거리 저격병(Sniper)
SNIPER_RADIUS: float = 18.0             # 저격병 히트박스 반경 (px)
SNIPER_MAX_HP: float = 60.0             # 저격병 최대 체력
SNIPER_TURN_RATE: float = 2.4           # 조준 회전 속도 (rad/s)
SNIPER_AIM_DURATION: float = 0.95       # 플레이어 추적 조준 시간 (초)
SNIPER_LOCK_DURATION: float = 0.18      # 사격 직전 사선 고정 시간 (초)
SNIPER_COOLDOWN: float = 0.85           # 사격 후 재조준 쿨다운 (초)
SNIPER_BULLET_SPEED: float = 1850.0     # 저격 탄환 비행 속도 (px/s)
SNIPER_BULLET_RADIUS: float = 5.0       # 탄환 피격 반경 (px)
SNIPER_BULLET_DAMAGE: float = 20.0      # 플레이어 피격 피해량
SNIPER_KITE_SPEED: float = 110.0        # 거리 유지 후퇴 속도 (px/s)
SNIPER_REPOSITION_SPEED: float = 165.0  # 사선 확보 위치 선정 이동 속도 (px/s)
SNIPER_MIN_DISTANCE: float = 400.0      # 최소 안전거리 (이내 진입 시 후퇴)

# 4.3 근접 추격병(Chaser)
CHASER_RADIUS: float = 16.0             # 날렵한 근접 몬스터 반경 (px)
CHASER_MAX_HP: float = 50.0             # 추격병 최대 체력
CHASER_MOVE_SPEED: float = 495.0        # 고속 접근 이동 속도 (px/s, 플레이어 기본 이속 460보다 빠름)
CHASER_TURN_RATE: float = 7.5           # 민첩한 방향 전환 회전 속도 (rad/s)
CHASER_ATTACK_RANGE: float = 54.0       # 근접 공격 개시 사거리 (px)
CHASER_WINDUP_DURATION: float = 0.13    # 공격 예비 전조 시간 (초)
CHASER_ATTACK_DURATION: float = 0.12    # 공격 휘두르기 타격 지속 시간 (초)
CHASER_ATTACK_COOLDOWN: float = 0.75    # 공격 후 쿨다운 대기시간 (초)
CHASER_ATTACK_DAMAGE: float = 15.0      # 근접 타격 피해량

# ==========================================
# 5. 불릿타임 설정
# ==========================================
BULLET_TIME_SCALE: float = 0.18          # 기본 불릿타임 감속 배율 (적 압박 유지)
BULLET_TIME_DURATION: float = 0.90       # 불릿타임 기본 지속 시간 (초)
CHAIN_DASH_KILL_REWARD_TIME: float = 0.55 # 연쇄 처치 시 불릿타임 추가 충전 (초)
BULLET_TIME_FAST_SCALE: float = 1.00     # 돌진 초반 급발진 구간 시간 배율 (100% 실시간 초고속 관통)
BULLET_TIME_DEEP_SCALE: float = 0.12     # 돌진 후반 슬로우 관성 구간 배율

# ==========================================
# 6. 타격감·잔상·시네마틱 연출 설정
# ==========================================
HIT_STOP_DURATION: float = 0.08         # 돌진 적중 시 프레임 정지 시간 (초)
SCREEN_SHAKE_INTENSITY: float = 14.0    # 돌진 적중 시 화면 진동 강도 (px)
SCREEN_SHAKE_DURATION: float = 0.16     # 화면 진동 지속 시간 (초)
CAMERA_KICK_STRENGTH: float = 16.0      # 돌진 방향 카메라 킥 반동 강도 (px)
CAMERA_KICK_DURATION: float = 0.14      # 카메라 킥 복귀 지속 시간 (초)

# 캐릭터 스프라이트 잔상
AFTERIMAGE_LIFETIME: float = 0.13       # 일섬 잔상 지속 시간 (scaled 초)
AFTERIMAGE_SPAWN_INTERVAL: float = 0.008 # 일섬 잔상 생성 간격 (초반 급발진 구간 촘촘한 잔상)
AFTERIMAGE_MAX_ALPHA: float = 0.65      # 일섬 잔상 초기 투명도 (0.0~1.0)

# 참격선 & 스파크 VFX
SLASH_CUT_LENGTH: float = 260.0         # 일섬 참격선 길이 (px)
SLASH_CUT_DURATION: float = 0.18        # 일섬 참격선 지속 시간 (초)
SLASH_SPARK_COUNT: int = 14             # 적 처치 시 전방 불티 스파크 개수

# 림버스풍 사선 시네마틱 프레임
CINEMATIC_MAX_SLANT_RAD: float = 0.065  # 최대 사선 기울기 (rad, 약 ±3.7°)
CINEMATIC_DASH_BAR_ALPHA: float = 0.72  # 돌진 중 사선 바 투명도
CINEMATIC_DASH_INSET: float = 68.0      # 돌진 중 사선 바 중앙 여백 (px)
CINEMATIC_SPEEDLINE_COUNT: int = 30     # 돌진 중 사선 스피드라인 개수 (고밀도 촘촘 배치)

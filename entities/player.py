"""
player.py
플레이어 엔티티 모듈.
WASD 8방향 정규화 이동 및 향후 구르기, 돌진 FSM의 기초가 되는 엔티티입니다.
"""

import math
from typing import Any
import pico2d
from sdl2 import (
    SDL_KEYDOWN, SDL_KEYUP,
    SDLK_w, SDLK_a, SDLK_s, SDLK_d,
    SDLK_SPACE,
    SDL_MOUSEMOTION, SDL_MOUSEBUTTONDOWN,
    SDL_BUTTON_LEFT, SDL_BUTTON_RIGHT
)
import game_world
import game_framework
import config
import sound_manager
from entities import vfx
import image_manager
from entities.shuriken import Shuriken

# 플레이어 상태 머신(FSM) 상수
STATE_NORMAL: int = 0
STATE_ROLL: int = 1
STATE_DASH: int = 2
STATE_BULLET_TIME: int = 3


class Player:
    def __init__(self, x: float = 640.0, y: float = 360.0) -> None:
        self.x: float = x
        self.y: float = y
        self.radius: float = config.PLAYER_RADIUS
        self.move_speed: float = config.PLAYER_MOVE_SPEED

        # 플레이어 체력 및 피격 파라미터
        self.max_hp: float = config.PLAYER_MAX_HP
        self.hp: float = self.max_hp
        self.is_dead: bool = False
        self.damage_flash_timer: float = 0.0

        # 플레이어 FSM 상태
        self.state: int = STATE_NORMAL

        # 구르기(Roll) 파라미터 (PRD 2절: 순간 가속 포지셔닝, I-Frame 없음, 쿨다운 존재)
        self.roll_speed: float = config.PLAYER_ROLL_SPEED
        self.roll_duration: float = config.PLAYER_ROLL_DURATION
        self.roll_cooldown: float = config.PLAYER_ROLL_COOLDOWN
        self.roll_timer: float = 0.0            # 구르기 잔여 시간 타이머
        self.roll_cooldown_timer: float = 0.0   # 쿨다운 타이머
        self.roll_dir_x: float = 1.0            # 구르기 진행 방향
        self.roll_dir_y: float = 0.0
        self.last_move_dir: tuple[float, float] = (1.0, 0.0)  # 마지막 이동 방향 기록

        # 돌진 일섬(Dash) 파라미터 (PRD 3.3절: 관성 계승 일섬, 텔레포트 및 50% 관통 데미지)
        self.dash_speed: float = config.PLAYER_DASH_SPEED
        self.dash_distance: float = config.PLAYER_DASH_DISTANCE
        self.dash_duration: float = self.dash_distance / self.dash_speed
        self.dash_timer: float = 0.0
        self.dash_dir_x: float = 1.0
        self.dash_dir_y: float = 0.0
        self.dash_base_damage: float = 0.0      # 최초 타겟에게 가해진 데미지 (관통 50% 계산 기준)
        self.dash_hit_enemies: set[int] = set() # 관통 궤적 상 이미 타격된 적 id 집합

        # 불릿타임 및 연쇄 돌진 파라미터 (PRD 3.4절)
        self.bullet_time_duration: float = getattr(config, 'BULLET_TIME_DURATION', 3.0)
        self.bullet_time_timer: float = 0.0
        self.dash_killed_any: bool = False      # 이번 돌진(최초/연쇄)에서 적 처치 여부
        self.in_bullet_time_dash: bool = False  # 불릿타임 중 연쇄 돌진 진행 중 플래그
        self.chain_kill_count: int = 0          # 불릿타임 내 누적 처치 수
        self._bullet_tick_accum: float = 0.0    # 불릿타임 초침 사운드 누적 타이머

        # 청록색 궤적 잔상 관리 (PRD 5.2절)
        # 각 잔상: [x, y, timer, max_timer, dir_x, dir_y]
        self.afterimages: list[list[float]] = []
        self.afterimage_spawn_timer: float = 0.0

        # 탄창 자원 관리 (config.PLAYER_MAX_AMMO)
        self.max_ammo: int = config.PLAYER_MAX_AMMO
        self.current_ammo: int = self.max_ammo

        # 키보드 입력 상태 플래그
        self.key_up: bool = False
        self.key_down: bool = False
        self.key_left: bool = False
        self.key_right: bool = False

        # 바라보는 방향 및 마우스 위치 (캔버스 좌표계 기준)
        self.mouse_x: float = x
        self.mouse_y: float = y

        # 스프라이트 시트 애니메이션 상태
        self.anim_time: float = 0.0
        self.is_moving: bool = False
        self.facing_x: float = 1.0
        self.throw_dir_x: float = 1.0
        self.throw_anim_duration: float = config.PLAYER_THROW_ANIM_DURATION
        self.throw_anim_timer: float = 0.0
        self.run_dust_timer: float = 0.0

    def shoot_shuriken(self) -> None:
        """
        혼령 수리검 발사 로직
        - 탄창이 있을 때만 발사
        - 플레이어 위치 -> 마우스 좌표 방향 벡터 정규화 후 수리검 투척
        """
        if self.current_ammo <= 0:
            return

        to_x = self.mouse_x - self.x
        to_y = self.mouse_y - self.y
        dist = math.hypot(to_x, to_y)

        # 마우스와 완전히 겹쳐있는 경우 기본 오른쪽 방향
        if dist > 0.0:
            dir_x = to_x / dist
            dir_y = to_y / dist
        else:
            dir_x, dir_y = 1.0, 0.0

        # 약간 앞에서 발사되도록 오프셋 적용
        spawn_x = self.x + dir_x * (self.radius + 5.0)
        spawn_y = self.y + dir_y * (self.radius + 5.0)

        shuriken = Shuriken(spawn_x, spawn_y, dir_x, dir_y, owner=self)
        game_world.add_object(shuriken, game_world.LAYER_PROJECTILE)

        self.current_ammo -= 1
        self.throw_dir_x = dir_x
        if abs(dir_x) > 1e-4:
            self.facing_x = 1.0 if dir_x > 0.0 else -1.0
        self.throw_anim_timer = self.throw_anim_duration
        sound_manager.play_sfx('sfx_throw')

    def handle_event(self, event: Any) -> None:
        """키보드 및 마우스 입력 이벤트 처리"""
        if event.type == SDL_KEYDOWN:
            if event.key == SDLK_w:
                self.key_up = True
            elif event.key == SDLK_s:
                self.key_down = True
            elif event.key == SDLK_a:
                self.key_left = True
            elif event.key == SDLK_d:
                self.key_right = True
            elif event.key == SDLK_SPACE:
                self.start_roll()
        elif event.type == SDL_KEYUP:
            if event.key == SDLK_w:
                self.key_up = False
            elif event.key == SDLK_s:
                self.key_down = False
            elif event.key == SDLK_a:
                self.key_left = False
            elif event.key == SDLK_d:
                self.key_right = False
        elif event.type == SDL_MOUSEMOTION:
            # SDL 마우스 y좌표(상단 0)를 pico2d 데카르트 좌표계(하단 0)로 반전 변환
            self.mouse_x = float(event.x)
            self.mouse_y = float(config.CANVAS_HEIGHT - 1 - event.y)
        elif event.type == SDL_MOUSEBUTTONDOWN:
            if event.button == SDL_BUTTON_LEFT:
                # 마우스 좌표 동기화 후 수리검 발사
                self.mouse_x = float(event.x)
                self.mouse_y = float(config.CANVAS_HEIGHT - 1 - event.y)
                self.shoot_shuriken()
            elif event.button == SDL_BUTTON_RIGHT:
                # 마우스 좌표 동기화 후 우클릭 타겟 돌진 또는 연쇄 돌진 발동 시도
                self.mouse_x = float(event.x)
                self.mouse_y = float(config.CANVAS_HEIGHT - 1 - event.y)
                if self.state == STATE_BULLET_TIME:
                    self.start_chain_dash()
                else:
                    self.try_trigger_dash()

    def find_aim_assist_target(self, allow_all_alive: bool = False) -> Any:
        """
        마우스 커서 위치(mouse_x, mouse_y)를 기준으로 가장 가까운 유효 돌진 타겟을 탐색 (스마트 에임 어시스트).
        - allow_all_alive == False (일반 상태): 수리검이 꽂혀있거나 배후 처형 가능(is_dash_target == True)한 적만 탐색.
        - allow_all_alive == True (불릿타임 상태): 생존해 있는 모든 적(not is_dead and hp > 0)을 연쇄 처형 대상으로 탐색.
        - 반환값: 유효 반경(config.PLAYER_AIM_ASSIST_RADIUS) 내 최단 거리 적 엔티티 (없으면 None).
        """
        enemies = game_world.world[game_world.LAYER_ENEMY]
        best_target = None
        min_dist = float('inf')
        assist_radius = getattr(config, 'PLAYER_AIM_ASSIST_RADIUS', 160.0)

        for enemy in enemies:
            if getattr(enemy, 'is_dead', False) or getattr(enemy, 'hp', 0.0) <= 0.0:
                continue

            # 일반 상태에서는 수리검 표식 또는 처형 상태인 적만 유효
            if not allow_all_alive and not getattr(enemy, 'is_dash_target', False):
                continue

            dist = math.hypot(self.mouse_x - enemy.x, self.mouse_y - enemy.y)
            if dist <= (enemy.radius + assist_radius) and dist < min_dist:
                min_dist = dist
                best_target = enemy

        return best_target

    def try_trigger_dash(self) -> bool:
        """
        우클릭 시 스마트 에임 어시스트로 표식 적을 찾아 최초 돌진(일섬) 발동
        """
        if self.state == STATE_ROLL:
            return False

        target = self.find_aim_assist_target(allow_all_alive=False)
        if target is not None:
            self.start_dash(target)
            return True
        return False

    def start_dash(self, target: Any) -> None:
        """
        최초 돌진 (텔레포트 & 관성 계승 일섬 발동)
        PRD 3.3절 명세:
        1. 발동 시점의 'Player -> Target' 방향 벡터 정규화 -> 관성 방향(dash_dir) 저장
        2. 타겟 위치로 텔레포트
        3. 타겟의 수리검 전량 회수 (탄창 복구)
        4. 데미지 계산 및 적용:
           - is_executable == True: target.max_hp (100% 즉사 처형)
           - 일반 상태: max(1, retrieved) * 40.0
        5. dash_base_damage 기록 및 dash_hit_enemies 초기화
        6. STATE_DASH FSM 전이
        """
        # 박힌 수리검이 있으면 해당 수리검의 진입 비행 방향(박힌 쪽 -> 적 관통)을 돌진 방향으로 사용
        embedded = getattr(target, 'embedded_shurikens', None)
        used_shuriken_dir = False
        if embedded:
            last_shuriken = embedded[-1]
            s_dx = float(getattr(last_shuriken, 'dir_x', 0.0))
            s_dy = float(getattr(last_shuriken, 'dir_y', 0.0))
            s_dist = math.hypot(s_dx, s_dy)
            if s_dist > 1e-5:
                self.dash_dir_x = s_dx / s_dist
                self.dash_dir_y = s_dy / s_dist
                used_shuriken_dir = True

        if not used_shuriken_dir:
            to_x = target.x - self.x
            to_y = target.y - self.y
            dist = math.hypot(to_x, to_y)
            if dist > 0.0:
                self.dash_dir_x = to_x / dist
                self.dash_dir_y = to_y / dist
            else:
                self.dash_dir_x, self.dash_dir_y = 1.0, 0.0

        # 수리검이 박힌 쪽 직전 위치로 순간이동 후 안전 경계/장애물 보정
        entry_offset = (getattr(target, 'radius', 20.0) + 18.0) if used_shuriken_dir else 0.0
        self.x = max(self.radius, min(config.CANVAS_WIDTH - self.radius, target.x - self.dash_dir_x * entry_offset))
        self.y = max(self.radius, min(config.CANVAS_HEIGHT - self.radius, target.y - self.dash_dir_y * entry_offset))
        for obs in game_world.world[game_world.LAYER_OBSTACLE]:
            if hasattr(obs, 'resolve_entity_collision'):
                obs.resolve_entity_collision(self)

        # 박힌 수리검 일괄 회수
        target.retrieve_all_shurikens()

        # 돌진 대상 반드시 일격 즉사 처형 (데미지 기반 시스템 폐기)
        target.hp = 0.0
        target.is_dead = True
        self.dash_base_damage = target.max_hp
        self.dash_hit_enemies = {id(target)}
        self.dash_killed_any = True

        # 타격감 연출: Hit-Stop 0.08초, 방향성 카메라 킥, 참격선/불티, 발밑 먼지 및 잔상
        sound_manager.play_sfx('sfx_dash')
        sound_manager.play_sfx('sfx_execute')
        game_framework.start_hit_stop(config.HIT_STOP_DURATION)
        game_framework.start_screen_shake(config.SCREEN_SHAKE_INTENSITY, config.SCREEN_SHAKE_DURATION)
        game_framework.start_camera_kick(self.dash_dir_x, self.dash_dir_y, config.CAMERA_KICK_STRENGTH)
        vfx.spawn_slash_impact(target.x, target.y, self.dash_dir_x, self.dash_dir_y)
        vfx.spawn_dust_burst(self.x, self.y - 24.0, self.dash_dir_x, self.dash_dir_y, count=5)
        if hasattr(target, 'hit_flash_timer'):
            target.hit_flash_timer = 0.16
        self.dash_timer = self.dash_duration
        if abs(self.dash_dir_x) > 1e-4:
            self.facing_x = 1.0 if self.dash_dir_x > 0.0 else -1.0
        self._spawn_dash_afterimage()

        # FSM 상태 전이 (산데비스탄 돌진: 초반 급발진 0.65x -> 후반 딥 슬로우 0.08x)
        self.state = STATE_DASH
        self.afterimage_spawn_timer = 0.0
        game_framework.set_time_scale(config.BULLET_TIME_FAST_SCALE)

    def _move_with_obstacles(self, dx: float, dy: float) -> None:
        """
        고속 이동(돌진/구르기) 시 얇은 벽(36px)을 뚫고 지나가는 터널링(Tunneling)을 방지하기 위해
        12px 이하 서브스텝으로 나누어 이동하며 매 스텝 장애물 충돌을 보정합니다.
        """
        total = math.hypot(dx, dy)
        if total <= 1e-6:
            return
        steps = max(1, int(math.ceil(total / 12.0)))
        sx = dx / steps
        sy = dy / steps
        obstacles = game_world.world[game_world.LAYER_OBSTACLE]
        for _ in range(steps):
            self.x = max(self.radius, min(config.CANVAS_WIDTH - self.radius, self.x + sx))
            self.y = max(self.radius, min(config.CANVAS_HEIGHT - self.radius, self.y + sy))
            for obs in obstacles:
                if hasattr(obs, 'resolve_entity_collision'):
                    obs.resolve_entity_collision(self)

    def update_dash(self, dt: float) -> None:
        prev_x = self.x
        prev_y = self.y

        move_dt = min(dt, max(0.0, self.dash_timer))
        prog = 1.0 - max(0.0, min(1.0, self.dash_timer / max(1e-5, self.dash_duration)))
        # 초반 40% 구간은 급발진(0.65x -> 0.08x 감속) 후, 나머지 60%는 딥 슬로우(0.08x)로 투척 여유 확보
        if prog < 0.40:
            t_fast = prog / 0.40
            dyn_scale = config.BULLET_TIME_FAST_SCALE + (config.BULLET_TIME_DEEP_SCALE - config.BULLET_TIME_FAST_SCALE) * t_fast
        else:
            dyn_scale = config.BULLET_TIME_DEEP_SCALE
        game_framework.set_time_scale(dyn_scale)
        # 초반 폭발적 가속 -> 후반 감속 (config 기반)
        speed_mult = config.PLAYER_DASH_BURST_START + (config.PLAYER_DASH_BURST_END - config.PLAYER_DASH_BURST_START) * prog
        self.dash_timer -= dt
        step_dist = self.dash_speed * speed_mult * move_dt
        self._move_with_obstacles(self.dash_dir_x * step_dist, self.dash_dir_y * step_dist)

        # 이동 중 캐릭터 스프라이트 잔상 생성 (주기적 샘플링)
        self.afterimage_spawn_timer += dt
        if self.afterimage_spawn_timer >= config.AFTERIMAGE_SPAWN_INTERVAL:
            self.afterimage_spawn_timer = 0.0
            self._spawn_dash_afterimage()

        # 이번 프레임의 이동 선분 (prev_x, prev_y) -> (self.x, self.y)
        seg_dx = self.x - prev_x
        seg_dy = self.y - prev_y
        seg_len_sq = seg_dx * seg_dx + seg_dy * seg_dy

        for enemy in game_world.world[game_world.LAYER_ENEMY]:
            enemy_id = id(enemy)
            if (
                getattr(enemy, 'is_dead', False)
                or getattr(enemy, 'hp', 0.0) <= 0.0
                or enemy_id in self.dash_hit_enemies
            ):
                continue

            # 선분 vs 원 최단 거리 계산 (터널링 방지 궤적 판정)
            hit_dist = self.radius + enemy.radius
            if seg_len_sq > 0.0:
                t = ((enemy.x - prev_x) * seg_dx + (enemy.y - prev_y) * seg_dy) / seg_len_sq
                t_clamped = max(0.0, min(1.0, t))
                closest_x = prev_x + t_clamped * seg_dx
                closest_y = prev_y + t_clamped * seg_dy
                dist = math.hypot(enemy.x - closest_x, enemy.y - closest_y)
            else:
                dist = math.hypot(enemy.x - self.x, enemy.y - self.y)

            if dist <= hit_dist:
                self.dash_hit_enemies.add(enemy_id)

                # 방패병 정면 방어 판정 (배후/측면 관통이면 즉사, 정면이면 방패 방어)
                if getattr(enemy, 'enemy_type', '') == 'shielder':
                    dot = enemy.dir_x * self.dash_dir_x + enemy.dir_y * self.dash_dir_y
                    if dot <= 0.0:
                        enemy.shield_flash_timer = 0.2
                        sound_manager.play_sfx('sfx_ricochet')
                        game_framework.start_hit_stop(0.05)
                        game_framework.start_screen_shake(6.0, 0.08)
                        continue

                # 관통 궤적 적중 시 무조건 일격 즉사 처형!
                enemy.hp = 0.0
                enemy.is_dead = True
                self.dash_killed_any = True
                sound_manager.play_sfx('sfx_execute')
                if hasattr(enemy, 'hit_flash_timer'):
                    enemy.hit_flash_timer = 0.14
                if hasattr(enemy, 'release_embedded_shurikens'):
                    enemy.release_embedded_shurikens()
                game_framework.start_hit_stop(0.05)
                game_framework.start_screen_shake(10.0, 0.12)
                game_framework.start_camera_kick(self.dash_dir_x, self.dash_dir_y, 14.0)
                vfx.spawn_slash_impact(enemy.x, enemy.y, self.dash_dir_x, self.dash_dir_y)

        if self.dash_timer <= 0.0:
            # 돌진이 끝에 도달하면 불릿타임도 함께 종료 (돌진 중 표식 적에게 재돌진 시에만 연쇄 유지)
            self.in_bullet_time_dash = False
            self.exit_bullet_time()

    def enter_bullet_time(self) -> None:
        """
        처치 리셋 발동 및 불릿타임 상태 진입 (PRD 3.4절)
        - FSM 상태를 STATE_BULLET_TIME으로 전이
        - 전역 시간 배율을 BULLET_TIME_SCALE (0.1)로 감속
        - 현실 시간(Unscaled Time) 기준 타이머를 BULLET_TIME_DURATION으로 설정
        - dash_killed_any 초기화 및 체인 킬 카운트 1 시작
        """
        self.state = STATE_BULLET_TIME
        self.bullet_time_timer = self.bullet_time_duration
        self.dash_killed_any = False
        self.chain_kill_count = 1
        self._bullet_tick_accum = 0.0
        sound_manager.play_sfx('sfx_bullet_enter')
        game_framework.set_time_scale(config.BULLET_TIME_SCALE)

    def exit_bullet_time(self) -> None:
        """불릿타임 만료 시 일반 상태 복귀 및 시간 배율 정상화(1.0)"""
        self.state = STATE_NORMAL
        self.bullet_time_timer = 0.0
        self.in_bullet_time_dash = False
        game_framework.set_time_scale(1.0)

    def update_bullet_time(self, unscaled_dt: float) -> None:
        """불릿타임 실제 시간 타이머 차감, 초침 사운드 및 만료 처리"""
        self.bullet_time_timer -= unscaled_dt
        self._bullet_tick_accum += unscaled_dt
        if self._bullet_tick_accum >= 0.35:
            self._bullet_tick_accum -= 0.35
            sound_manager.play_sfx('sfx_bullet_tick')
        if self.bullet_time_timer <= 0.0:
            self.exit_bullet_time()

    def start_chain_dash(self) -> bool:
        """
        불릿타임 중 연쇄 돌진/처형 (Hyper Chain Execution) 발동.
        - 스마트 에임 어시스트로 마우스 커서 부근(160px)의 수리검 표식이 있는 적을 락온 타겟팅.
        - 표식 타겟이 없으면 발동하지 않고 False 반환 (미스클릭 방지).
        """
        target = self.find_aim_assist_target(allow_all_alive=False)
        if target is None:
            return False

        to_x = target.x - self.x
        to_y = target.y - self.y
        dist = math.hypot(to_x, to_y)
        if dist > 0.0:
            self.dash_dir_x = to_x / dist
            self.dash_dir_y = to_y / dist
        else:
            self.dash_dir_x, self.dash_dir_y = 1.0, 0.0

        # 방패병 정면 방어 판정
        is_shielder = getattr(target, 'enemy_type', '') == 'shielder'
        guarded = False
        if is_shielder:
            dot = target.dir_x * self.dash_dir_x + target.dir_y * self.dash_dir_y
            if dot <= 0.0:
                guarded = True

        if guarded:
            # 방패병 정면에 막힘: 데미지 0, 튕김 이펙트, 불릿타임 유지
            target.shield_flash_timer = 0.2
            sound_manager.play_sfx('sfx_ricochet')
            game_framework.start_hit_stop(0.08)
            game_framework.start_screen_shake(8.0, 0.1)
            self.x = target.x - self.dash_dir_x * (target.radius + self.radius + 6.0)
            self.y = target.y - self.dash_dir_y * (target.radius + self.radius + 6.0)
            self.dash_killed_any = False
        else:
            # 순간이동 및 일격 처형
            self.x = target.x
            self.y = target.y

            target.retrieve_all_shurikens()
            target.hp = 0.0
            target.is_dead = True
            self.dash_killed_any = True
            self.chain_kill_count += 1

            # 불릿타임 시간 충전
            reward_time = getattr(config, 'CHAIN_DASH_KILL_REWARD_TIME', 1.2)
            self.bullet_time_timer = min(self.bullet_time_duration, self.bullet_time_timer + reward_time)

            # 타격감 연출
            sound_manager.play_sfx('sfx_dash')
            sound_manager.play_sfx('sfx_execute')
            game_framework.start_hit_stop(config.HIT_STOP_DURATION)
            game_framework.start_screen_shake(config.SCREEN_SHAKE_INTENSITY, config.SCREEN_SHAKE_DURATION)
            game_framework.start_camera_kick(self.dash_dir_x, self.dash_dir_y, config.CAMERA_KICK_STRENGTH)
            vfx.spawn_slash_impact(target.x, target.y, self.dash_dir_x, self.dash_dir_y)
            vfx.spawn_dust_burst(self.x, self.y - 24.0, self.dash_dir_x, self.dash_dir_y, count=5)
            if hasattr(target, 'hit_flash_timer'):
                target.hit_flash_timer = 0.16

        self.dash_base_damage = getattr(config, 'CHAIN_DASH_DAMAGE', 200.0)
        self.dash_hit_enemies = {id(target)}
        self.in_bullet_time_dash = True
        self.dash_timer = self.dash_duration
        self.state = STATE_DASH
        self.afterimage_spawn_timer = 0.0
        if abs(self.dash_dir_x) > 1e-4:
            self.facing_x = 1.0 if self.dash_dir_x > 0.0 else -1.0
        self._spawn_dash_afterimage()
        return True

    def start_roll(self) -> None:
        """
        구르기(Roll) 시작 처리.
        - STATE_NORMAL 또는 STATE_BULLET_TIME 상태에서 쿨타임이 없으면 발동.
        - STATE_BULLET_TIME 중 발동 시 불릿타임을 즉시 해제하고 정상 속도로 구르기 탈출.
        """
        if self.state not in (STATE_NORMAL, STATE_BULLET_TIME) or self.roll_cooldown_timer > 0.0:
            return

        if self.state == STATE_BULLET_TIME:
            self.exit_bullet_time()

        dx = int(self.key_right) - int(self.key_left)
        dy = int(self.key_up) - int(self.key_down)
        direction_length = math.hypot(dx, dy)

        if direction_length > 0.0:
            self.roll_dir_x = dx / direction_length
            self.roll_dir_y = dy / direction_length
        else:
            last_dir_x, last_dir_y = self.last_move_dir
            last_direction_length = math.hypot(last_dir_x, last_dir_y)
            if last_direction_length > 0.0:
                self.roll_dir_x = last_dir_x / last_direction_length
                self.roll_dir_y = last_dir_y / last_direction_length
            else:
                mouse_dir_x = self.mouse_x - self.x
                mouse_dir_y = self.mouse_y - self.y
                mouse_direction_length = math.hypot(mouse_dir_x, mouse_dir_y)
                if mouse_direction_length > 0.0:
                    self.roll_dir_x = mouse_dir_x / mouse_direction_length
                    self.roll_dir_y = mouse_dir_y / mouse_direction_length
                else:
                    self.roll_dir_x, self.roll_dir_y = 1.0, 0.0

        self.state = STATE_ROLL
        self.roll_timer = self.roll_duration
        self.roll_cooldown_timer = self.roll_cooldown
        vfx.spawn_dust_burst(self.x, self.y - 24.0, self.roll_dir_x, self.roll_dir_y, count=4)
        sound_manager.play_sfx('sfx_roll')

    def update_roll(self, dt: float) -> None:
        """
        # TODO(Copilot): 구르기 물리 이동 및 상태 전이
        # PRD 2절 명세:
        # 1. self.roll_timer -= dt
        # 2. 구르기 속도로 순간 가속 이동:
        #    - self.x += self.roll_dir_x * self.roll_speed * dt
        #    - self.y += self.roll_dir_y * self.roll_speed * dt
        # 3. 화면 경계(CANVAS_WIDTH, CANVAS_HEIGHT) 클램핑
        # 4. self.roll_timer <= 0.0 이 되면:
        #    - self.state = STATE_NORMAL 상태 복귀
        """
        self.roll_timer -= dt
        self.x += self.roll_dir_x * self.roll_speed * dt
        self.y += self.roll_dir_y * self.roll_speed * dt

        self.x = max(self.radius, min(config.CANVAS_WIDTH - self.radius, self.x))
        self.y = max(self.radius, min(config.CANVAS_HEIGHT - self.radius, self.y))

        if self.roll_timer <= 0.0:
            self.state = STATE_NORMAL

    def update_movement(self, dt: float) -> None:
        """8방향 등속 이동 및 대각선 벡터 정규화"""
        dx = int(self.key_right) - int(self.key_left)
        dy = int(self.key_up) - int(self.key_down)

        direction_length = math.hypot(dx, dy)
        if direction_length > 0.0:
            self.is_moving = True
            dx /= direction_length
            dy /= direction_length
            self.last_move_dir = (dx, dy)
            if abs(dx) > 1e-4:
                self.facing_x = 1.0 if dx > 0.0 else -1.0
            self.x += dx * self.move_speed * dt
            self.y += dy * self.move_speed * dt
            self.run_dust_timer += dt
            if self.run_dust_timer >= 0.14:
                self.run_dust_timer = 0.0
                vfx.spawn_dust_burst(self.x, self.y - 24.0, dx, dy, count=1)
        else:
            self.is_moving = False
            self.run_dust_timer = 0.0

        self.x = max(self.radius, min(config.CANVAS_WIDTH - self.radius, self.x))
        self.y = max(self.radius, min(config.CANVAS_HEIGHT - self.radius, self.y))

    def take_damage(self, amount: float) -> None:
        """
        플레이어 피격 데미지 처리 (1피격 즉사 규칙).
        - 주의(기획 규칙): 구르기(STATE_ROLL) 상태라도 I-Frame(무적)이 없으므로 회피 불가, 그대로 사망!
        - 단, 일섬 관통 돌진(STATE_DASH) 중에는 관통 무적을 보장하여 억울한 스침 피격 방지.
        """
        if self.is_dead or self.state == STATE_DASH:
            return
        self.hp = max(0.0, self.hp - amount)
        if self.hp <= 0.0:
            self.is_dead = True
        self.damage_flash_timer = 0.15
        sound_manager.play_sfx('sfx_player_hit')
        game_framework.start_screen_shake(12.0, 0.18)

    def update(self, scaled_dt: float, unscaled_dt: float) -> None:
        """프레임 업데이트 (FSM 상태별 처리 및 쿨다운/잔상 차감)"""
        # 피격 섬광 타이머 차감
        if self.damage_flash_timer > 0.0:
            self.damage_flash_timer = max(0.0, self.damage_flash_timer - unscaled_dt)

        # 잔상 타이머 갱신 (불릿타임/돌진 감속과 동기화된 scaled_dt 기준 감쇄)
        for img in self.afterimages:
            img[2] -= scaled_dt
        self.afterimages = [img for img in self.afterimages if img[2] > 0.0]

        # 쿨다운 및 애니메이션 타이머 갱신
        if self.roll_cooldown_timer > 0.0:
            self.roll_cooldown_timer = max(0.0, self.roll_cooldown_timer - scaled_dt)
        if self.throw_anim_timer > 0.0:
            self.throw_anim_timer = max(0.0, self.throw_anim_timer - unscaled_dt)
        self.anim_time += scaled_dt

        # FSM 상태별 이동 처리
        if self.state == STATE_DASH:
            # 돌진 자체도 불릿타임(scaled_dt)으로 느리게 진행되며, 수리검만 실시간(unscaled_dt)으로 날아감
            self.update_dash(scaled_dt)
        elif self.state == STATE_ROLL:
            self.update_roll(scaled_dt)
        elif self.state == STATE_BULLET_TIME:
            self.update_bullet_time(unscaled_dt)
        else:
            self.update_movement(scaled_dt)

    def _spawn_dash_afterimage(self) -> None:
        """현재 대시 진행도에 해당하는 프레임 인덱스와 함께 캐릭터 잔상을 등록"""
        prog = 1.0 - max(0.0, min(1.0, self.dash_timer / max(1e-5, self.dash_duration)))
        frame_idx = min(7, int(prog * 8.0))
        self.afterimages.append([
            self.x, self.y,
            config.AFTERIMAGE_LIFETIME, config.AFTERIMAGE_LIFETIME,
            self.dash_dir_x, self.dash_dir_y, frame_idx
        ])

    @staticmethod
    def _draw_sheet_frame(sheet: Any, frame_idx: int, cell_w: int, cell_h: int, x: float, y: float, scale: float, flip: str) -> None:
        """가변 셀 크기(cell_w x cell_h) 기반 스프라이트 시트에서 frame_idx 프레임을 추출해 동일 픽셀 밀도로 렌더링"""
        cols = max(1, sheet.w // cell_w)
        rows = max(1, sheet.h // cell_h)
        col = frame_idx % cols
        row_from_top = min(rows - 1, frame_idx // cols)
        row_bottom = (rows - 1 - row_from_top) * cell_h
        draw_w = int(round(cell_w * scale))
        draw_h = int(round(cell_h * scale))
        sheet.clip_composite_draw(col * cell_w, row_bottom, cell_w, cell_h, 0.0, flip, int(x), int(y), draw_w, draw_h)

    def draw(self) -> None:
        """플레이어 렌더링 (반투명 캐릭터 잔상, 일섬 궤적, 불릿타임 조준선 및 스프라이트 본체)"""
        pixel_scale = config.PIXEL_SCALE
        idle_sheet = image_manager.get_image('player_idle_sheet')
        run_sheet = image_manager.get_image('player_run_sheet')
        roll_sheet = image_manager.get_image('player_roll_sheet')
        dash_sheet = image_manager.get_image('player_dash_sheet')
        throw_sheet = image_manager.get_image('player_throw_sheet')
        fallback_sheet = image_manager.get_image('player_sheet')

        # 1. 반투명 캐릭터 스프라이트 잔상(Afterimage) 렌더링
        for img in self.afterimages:
            ix, iy, timer, max_timer, dir_x, dir_y = img[:6]
            frame_idx = img[6] if len(img) > 6 else 2
            progress = max(0.0, min(1.0, timer / max(1e-5, max_timer)))
            if dash_sheet is not None:
                flip = 'h' if dir_x < 0.0 else ''
                dash_sheet.opacify(config.AFTERIMAGE_MAX_ALPHA * progress)
                self._draw_sheet_frame(dash_sheet, frame_idx, 80, 64, ix, iy, pixel_scale, flip)
            else:
                alpha = int(220 * progress)
                rx = int(self.radius * (0.7 + 0.3 * progress))
                ry = int(self.radius * (0.7 + 0.3 * progress))
                pico2d.draw_rectangle(int(ix - rx), int(iy - ry), int(ix + rx), int(iy + ry), r=0, g=255, b=255, a=alpha)
                pico2d.draw_line(int(ix - dir_x * 30.0 * progress), int(iy - dir_y * 30.0 * progress), int(ix), int(iy), r=0, g=255, b=255, a=alpha)
        if dash_sheet is not None:
            dash_sheet.opacify(1.0)

        # 2. 불릿타임 스마트 락온 조준선 시각화 (표식 타겟이 포착된 경우에만 표시)
        if self.state == STATE_BULLET_TIME:
            target = self.find_aim_assist_target(allow_all_alive=False)
            if target is not None:
                # 스마트 락온된 연쇄 처형 대상 표시선 (Bright Neon Gold)
                pico2d.draw_line(int(self.x), int(self.y), int(target.x), int(target.y), r=255, g=220, b=50)
                # 타겟 주변 네온 다이아몬드 락온 브래킷
                tr = int(target.radius + 10.0)
                pico2d.draw_rectangle(int(target.x - tr), int(target.y - tr), int(target.x + tr), int(target.y + tr), r=255, g=220, b=50)
                pico2d.draw_line(int(target.x - tr - 4), int(target.y), int(target.x + tr + 4), int(target.y), r=255, g=220, b=50)
                pico2d.draw_line(int(target.x), int(target.y - tr - 4), int(target.x), int(target.y + tr + 4), r=255, g=220, b=50)
        elif self.state == STATE_DASH:
            # 일섬 관통 궤적 연출 (청록색 발광 삼중선)
            tail_x = int(self.x - self.dash_dir_x * 70.0)
            tail_y = int(self.y - self.dash_dir_y * 70.0)
            pico2d.draw_line(tail_x, tail_y, int(self.x), int(self.y), r=0, g=255, b=255)
            pico2d.draw_line(tail_x, tail_y + 1, int(self.x), int(self.y) + 1, r=0, g=255, b=255)
            pico2d.draw_line(tail_x, tail_y - 1, int(self.x), int(self.y) - 1, r=0, g=255, b=255)

        # 3. 발밑 접촉 그림자 + 본체 렌더링 (영혼 자객 스프라이트 + 피격 섬광)
        rx = self.radius * 0.7 if self.state == STATE_ROLL else self.radius
        ry = self.radius * 0.7 if self.state == STATE_ROLL else self.radius

        left = int(self.x - rx)
        bottom = int(self.y - ry)
        right = int(self.x + rx)
        top = int(self.y + ry)

        shadow_img = image_manager.get_image('shadow')
        if shadow_img is not None:
            shadow_w = 42 if self.state == STATE_ROLL else 52
            shadow_img.draw(int(self.x), int(self.y - 33), shadow_w, 20)

        idle_sheet = image_manager.get_image('player_idle_sheet')
        run_sheet = image_manager.get_image('player_run_sheet')
        roll_sheet = image_manager.get_image('player_roll_sheet')
        dash_sheet = image_manager.get_image('player_dash_sheet')
        throw_sheet = image_manager.get_image('player_throw_sheet')
        fallback_sheet = image_manager.get_image('player_sheet')

        if any((idle_sheet, run_sheet, roll_sheet, dash_sheet, throw_sheet, fallback_sheet)):
            pixel_scale = config.PIXEL_SCALE  # 전 상태 동일한 1.5x 픽셀 밀도 유지 (64x64 -> 96x96, 80x64 -> 120x96)
            blink_alpha = 0.35 if (self.damage_flash_timer > 0.0 and int(self.damage_flash_timer * 24.0) % 2 == 0) else 1.0
            for _sh in (idle_sheet, run_sheet, roll_sheet, dash_sheet, throw_sheet, fallback_sheet):
                if _sh is not None:
                    _sh.opacify(blink_alpha)
            if self.state == STATE_ROLL:
                face_dx = self.roll_dir_x
                flip = 'h' if face_dx < 0.0 else ''
                prog = 1.0 - max(0.0, min(1.0, self.roll_timer / max(1e-5, self.roll_duration)))
                if roll_sheet is not None:
                    self._draw_sheet_frame(roll_sheet, min(7, int(prog * 8.0)), 64, 64, self.x, self.y, pixel_scale, flip)
                elif fallback_sheet is not None:
                    fallback_sheet.clip_composite_draw(min(3, int(prog * 4.0)) * 64, 64, 64, 64, 0.0, flip, int(self.x), int(self.y), 96, 96)
            elif self.throw_anim_timer > 0.0 and throw_sheet is not None:
                face_dx = self.throw_dir_x
                flip = 'h' if face_dx < 0.0 else ''
                prog = 1.0 - max(0.0, min(1.0, self.throw_anim_timer / max(1e-5, self.throw_anim_duration)))
                self._draw_sheet_frame(throw_sheet, min(11, int(prog * 12.0)), 80, 64, self.x, self.y, pixel_scale, flip)
            elif self.state == STATE_DASH:
                face_dx = self.dash_dir_x
                flip = 'h' if face_dx < 0.0 else ''
                prog = 1.0 - max(0.0, min(1.0, self.dash_timer / max(1e-5, self.dash_duration)))
                if dash_sheet is not None:
                    self._draw_sheet_frame(dash_sheet, min(7, int(prog * 8.0)), 80, 64, self.x, self.y, pixel_scale, flip)
                elif fallback_sheet is not None:
                    fallback_sheet.clip_composite_draw(min(3, int(prog * 4.0)) * 64, 0, 64, 64, 0.0, flip, int(self.x), int(self.y), 96, 96)
            elif self.state == STATE_NORMAL and self.is_moving:
                face_dx = self.facing_x
                flip = 'h' if face_dx < 0.0 else ''
                if run_sheet is not None:
                    self._draw_sheet_frame(run_sheet, int(self.anim_time * config.PLAYER_RUN_ANIM_FPS) % 8, 80, 64, self.x, self.y, pixel_scale, flip)
                elif fallback_sheet is not None:
                    fallback_sheet.clip_composite_draw((int(self.anim_time * 10.0) % 4) * 64, 128, 64, 64, 0.0, flip, int(self.x), int(self.y), 96, 96)
            else:
                face_dx = (self.mouse_x - self.x) if self.state == STATE_BULLET_TIME else self.facing_x
                flip = 'h' if face_dx < 0.0 else ''
                if idle_sheet is not None:
                    self._draw_sheet_frame(idle_sheet, int(self.anim_time * config.PLAYER_IDLE_ANIM_FPS) % 6, 64, 64, self.x, self.y, pixel_scale, flip)
                elif fallback_sheet is not None:
                    fallback_sheet.clip_composite_draw((int(self.anim_time * 6.0) % 4) * 64, 192, 64, 64, 0.0, flip, int(self.x), int(self.y), 96, 96)

            if blink_alpha < 1.0:
                for _sh in (idle_sheet, run_sheet, roll_sheet, dash_sheet, throw_sheet, fallback_sheet):
                    if _sh is not None:
                        _sh.opacify(1.0)
        elif (img := image_manager.get_image('player')) is not None:
            if self.state == STATE_DASH:
                face_dx = self.dash_dir_x
            elif self.state == STATE_ROLL:
                face_dx = self.roll_dir_x
            else:
                face_dx = self.mouse_x - self.x
            flip = 'h' if face_dx < 0.0 else ''
            scale = 0.85 if self.state == STATE_ROLL else 1.0
            img.composite_draw(0.0, flip, int(self.x), int(self.y), int(img.w * scale), int(img.h * scale))
            if self.damage_flash_timer > 0.0:
                pico2d.draw_rectangle(left - 3, bottom - 3, right + 3, top + 3, r=255, g=60, b=60)
        else:
            if self.damage_flash_timer > 0.0:
                pico2d.draw_rectangle(left - 2, bottom - 2, right + 2, top + 2, r=255, g=60, b=60, filled=True)
                pico2d.draw_rectangle(left, bottom, right, top, r=255, g=255, b=255)
            else:
                pico2d.draw_rectangle(left, bottom, right, top, r=0, g=255, b=255)

        # 4. 잔여 탄창 시각화 (머리 위 미니 혼령 쿠나이 아이콘, 미로드 시 도형 폴백)
        kunai_on = image_manager.get_image('hud_kunai_on')
        kunai_off = image_manager.get_image('hud_kunai_off')
        spacing = 13.0 if kunai_on is not None else 11.0
        total_span = (self.max_ammo - 1) * spacing if self.max_ammo > 1 else 0.0
        start_x = self.x - total_span / 2.0
        ammo_y = self.y + 44.0
        for i in range(self.max_ammo):
            bx = start_x + i * spacing
            if kunai_on is not None and kunai_off is not None:
                icon = kunai_on if i < self.current_ammo else kunai_off
                icon.draw(int(bx), int(ammo_y), 12, 20)
            elif i < self.current_ammo:
                pico2d.draw_rectangle(int(bx - 3), int(ammo_y - 3), int(bx + 3), int(ammo_y + 3), r=0, g=255, b=255, filled=True)
            else:
                pico2d.draw_rectangle(int(bx - 1), int(ammo_y - 1), int(bx + 1), int(ammo_y + 1), r=0, g=90, b=90)

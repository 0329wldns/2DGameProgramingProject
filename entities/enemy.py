"""
enemy.py
적(Enemy) 베이스 클래스 모듈.
PRD 3.2절 및 4절 명세에 따른 시선 벡터(F) 회전 제한, 수리검 피격 내적(F·V) 판정,
일반 스택 누적 및 배후 일격사(처형 가능 상태) 활성화를 담당합니다.
"""

import math
from typing import Any
import pico2d
import game_world
import game_framework
import config
import sound_manager
import image_manager
import pathfinding
from entities.shuriken import STATE_FLYING, STATE_RETURNING, STATE_EMBEDDED


def segment_intersects_aabb(
    x1: float, y1: float, x2: float, y2: float,
    left: float, right: float, bottom: float, top: float
) -> tuple[bool, float]:
    """
    선분 (x1, y1) -> (x2, y2)와 AABB [left, right, bottom, top] 간의 교차 검사 (Liang-Barsky / Slab).
    교차 시 (True, t_enter), 비교차 시 (False, 0.0) 반환.
    t_enter는 P(t) = P1 + t * (P2 - P1) 에서의 매개변수 t (0.0 <= t <= 1.0).
    """
    dx = x2 - x1
    dy = y2 - y1

    t0 = 0.0
    t1 = 1.0

    if abs(dx) < 1e-9:
        if x1 < left or x1 > right:
            return False, 0.0
    else:
        inv_dx = 1.0 / dx
        tx1 = (left - x1) * inv_dx
        tx2 = (right - x1) * inv_dx
        t0 = max(t0, min(tx1, tx2))
        t1 = min(t1, max(tx1, tx2))
        if t0 > t1:
            return False, 0.0

    if abs(dy) < 1e-9:
        if y1 < bottom or y1 > top:
            return False, 0.0
    else:
        inv_dy = 1.0 / dy
        ty1 = (bottom - y1) * inv_dy
        ty2 = (top - y1) * inv_dy
        t0 = max(t0, min(ty1, ty2))
        t1 = min(t1, max(ty1, ty2))
        if t0 > t1:
            return False, 0.0

    return True, t0


class Enemy:
    def __init__(
        self,
        x: float,
        y: float,
        dir_x: float = -1.0,
        dir_y: float = 0.0,
        target: Any = None,
        max_hp: float = config.ENEMY_BASE_MAX_HP,
    ) -> None:
        self.x: float = x
        self.y: float = y
        self.radius: float = config.ENEMY_BASE_RADIUS

        # 체력 및 피격 데미지 설정
        self.max_hp: float = max_hp
        self.hp: float = self.max_hp
        self.shuriken_hit_damage: float = config.SHURIKEN_HIT_DAMAGE

        # 시선 단위 벡터 F = (dir_x, dir_y) 정규화 초기화
        length = math.hypot(dir_x, dir_y)
        if length > 0.0:
            self.dir_x: float = dir_x / length
            self.dir_y: float = dir_y / length
        else:
            self.dir_x = -1.0
            self.dir_y = 0.0

        # 회전 속도 제한 (rad/s)
        self.turn_rate: float = config.ENEMY_BASE_TURN_RATE
        self.target: Any = target

        # 스택 및 처형 상태 (PRD 3.2절)
        self.stack_count: int = 0
        self.is_executable: bool = False
        self.is_dead: bool = False
        self.is_hovered: bool = False           # 마우스 커서 호버 여부
        self.hit_flash_timer: float = 0.0       # 피격 시 순간 섬광 타이머
        self.embedded_shurikens: list[Any] = []
        # 귀속된 수리검의 적 중심 기준 상대 오프셋 리스트 [(offset_x, offset_y), ...]
        self._embedded_offsets: list[tuple[float, float]] = []

    @property
    def is_executable_by_dash(self) -> bool:
        """
        수리검 표식이 박혀 있거나 배후 처형 가능 상태(is_dash_target)인지 확인.
        데미지 기반 시스템을 폐기하고, 표식이 있는 모든 적은 돌진 시 무조건 일격 즉사합니다.
        """
        return self.is_dash_target

    @property
    def is_dash_target(self) -> bool:
        """돌진(Dash)이 가능한 상태(수리검 표식이 꽂혀 있거나 배후 처형 가능 상태)인지 확인"""
        return (len(self.embedded_shurikens) > 0 or self.is_executable) and not self.is_dead and self.hp > 0.0

    def _is_point_clear(self, px: float, py: float, margin: float | None = None) -> bool:
        """좌표가 아레나 내부이며 모든 장애물과 충분한 여유를 두고 떨어져 있는지 검사합니다."""
        pad = (self.radius + 6.0) if margin is None else margin
        if px < pad or px > config.CANVAS_WIDTH - pad or py < pad or py > config.CANVAS_HEIGHT - pad:
            return False
        for obs in game_world.world[game_world.LAYER_OBSTACLE]:
            if (obs.left - pad) <= px <= (obs.right + pad) and (obs.bottom - pad) <= py <= (obs.top + pad):
                return False
        return True

    def _first_blocking_obs(self, x1: float, y1: float, x2: float, y2: float, pad: float) -> Any:
        """선분 (x1, y1) -> (x2, y2)를 가장 먼저 가로막는 장애물을 반환합니다."""
        blocking = None
        min_t = float('inf')
        for obs in game_world.world[game_world.LAYER_OBSTACLE]:
            hit, t = segment_intersects_aabb(
                x1, y1, x2, y2,
                obs.left - pad, obs.right + pad,
                obs.bottom - pad, obs.top + pad,
            )
            if hit and 0.0 <= t < min_t:
                min_t = t
                blocking = obs
        return blocking

    def update_facing(self, dt: float, target_x: float = None, target_y: float = None) -> None:
        """
        타겟(플레이어 또는 지정 좌표) 방향으로 시선 벡터 F를 회전하되,
        초당 최대 회전각(turn_rate * dt)으로 회전 속도를 제한합니다.
        """
        if target_x is None or target_y is None:
            if self.target is None:
                return
            to_x = self.target.x - self.x
            to_y = self.target.y - self.y
        else:
            to_x = target_x - self.x
            to_y = target_y - self.y

        if math.hypot(to_x, to_y) <= 1e-5:
            return

        current_angle = math.atan2(self.dir_y, self.dir_x)
        target_angle = math.atan2(to_y, to_x)

        # 최단 회전 각도 차이 계산 (-pi ~ +pi)
        diff = (target_angle - current_angle + math.pi) % (2.0 * math.pi) - math.pi
        max_step = self.turn_rate * dt

        if abs(diff) <= max_step:
            new_angle = target_angle
        else:
            new_angle = current_angle + (max_step if diff > 0.0 else -max_step)

        self.dir_x = math.cos(new_angle)
        self.dir_y = math.sin(new_angle)

    def attach_shuriken(self, shuriken: Any) -> None:
        """수리검을 적에게 귀속(STATE_EMBEDDED)시키고 상대 위치 오프셋을 기록합니다."""
        shuriken.state = STATE_EMBEDDED
        self.embedded_shurikens.append(shuriken)
        self._embedded_offsets.append((shuriken.x - self.x, shuriken.y - self.y))

    def retrieve_all_shurikens(self) -> int:
        """
        적에게 박힌 모든 수리검을 즉시 회수하여 플레이어 탄창으로 반환하고 월드에서 제거합니다.
        반환값: 회수된 수리검 개수
        """
        count = len(self.embedded_shurikens)
        for shuriken in self.embedded_shurikens:
            if shuriken.owner is not None:
                shuriken.owner.current_ammo = min(
                    shuriken.owner.max_ammo,
                    shuriken.owner.current_ammo + 1,
                )
            game_world.remove_object(shuriken)
        self.embedded_shurikens.clear()
        self._embedded_offsets.clear()
        self.stack_count = 0
        return count

    def release_embedded_shurikens(self) -> int:
        """
        적 사망 시 박혀있던 모든 수리검의 상태를 STATE_RETURNING으로 전환하여
        벽을 통과해 플레이어에게 날아가 자동 회수되도록 방출합니다.
        반환값: 방출된 수리검 개수
        """
        count = len(self.embedded_shurikens)
        for shuriken in self.embedded_shurikens:
            shuriken.state = STATE_RETURNING
        self.embedded_shurikens.clear()
        self._embedded_offsets.clear()
        self.stack_count = 0
        return count

    def resolve_shuriken_collision(self, shuriken: Any) -> bool:
        """
        # TODO(Copilot): 수리검 피격 충돌 검사 및 배후 내적(Dot Product) 판정 구현
        # PRD 3.1절 및 3.2절 명세:
        # 1. shuriken.state != STATE_FLYING 이거나 self.hp <= 0.0 이면 False 반환
        # 2. 원형 충돌 판정:
        #    - 적 중심(self.x, self.y)과 수리검 중심(shuriken.x, shuriken.y)의 거리(math.hypot) 계산
        #    - 거리가 (self.radius + shuriken.radius) 보다 크면 충돌하지 않았으므로 False 반환
        # 3. 배후 타격 판정을 위한 벡터 내적(Dot Product) 계산:
        #    - 공식: dot = self.dir_x * shuriken.dir_x + self.dir_y * shuriken.dir_y
        # 4. 내적 결과에 따른 분기 처리:
        #    - 배후 타격 (dot > 0.0):
        #        * 등 뒤 180도 이내 피격이므로 1회 적중 즉시 처형 가능 상태 활성화:
        #          self.is_executable = True
        #        * 기본 투사체 피해 적용: self.hp = max(0.0, self.hp - self.shuriken_hit_damage)
        #    - 정면 타격 (dot <= 0.0):
        #        * 일반 스택 1개 누적: self.stack_count += 1
        #        * 기본 투사체 피해 적용: self.hp = max(0.0, self.hp - self.shuriken_hit_damage)
        # 5. 수리검 귀속 처리:
        #    - self.attach_shuriken(shuriken) 호출하여 STATE_EMBEDDED 전환 및 적에게 귀속
        # 6. 충돌 처리 완료 후 True 반환
        """
        if self.is_dead or shuriken.state != STATE_FLYING or self.hp <= 0.0:
            return False

        distance = math.hypot(shuriken.x - self.x, shuriken.y - self.y)
        if distance > self.radius + shuriken.radius:
            return False

        dot = self.dir_x * shuriken.dir_x + self.dir_y * shuriken.dir_y
        if dot > 0.0:
            self.is_executable = True
        else:
            self.stack_count += 1

        self.hit_flash_timer = 0.12
        self.attach_shuriken(shuriken)
        sound_manager.play_sfx('sfx_hit')

        return True

    def update(self, scaled_dt: float, unscaled_dt: float) -> None:
        """적 상태 업데이트 (시선 회전 및 귀속된 수리검 위치 동기화)"""
        if self.hit_flash_timer > 0.0:
            self.hit_flash_timer = max(0.0, self.hit_flash_timer - unscaled_dt)

        if self.is_dead:
            return

        self.update_facing(scaled_dt)

        # 적 이동 시 박혀있는 수리검들의 위치도 함께 이동하도록 동기화
        for idx, shuriken in enumerate(self.embedded_shurikens):
            ox, oy = self._embedded_offsets[idx]
            shuriken.x = self.x + ox
            shuriken.y = self.y + oy

    def _draw_execution_marker(self, cx: float, cy: float) -> None:
        """
        처형 가능(일격사 확정) 상태일 때 머리 위에 표시되는 발광 처형 마커.
        동적 맥동(Pulse), 상하 부유(Bobbing), 이중 네온 테두리, 내부 단도 슬릿 및 하단 유도 화살표(▼) 포함.
        """
        import time
        t = time.time()
        bob = math.sin(t * 6.0) * 3.5
        pulse = 1.0 + 0.16 * math.sin(t * 8.0)

        ix = int(cx)
        iy = int(cy + bob)
        base_size = 14.0 * pulse
        isize = max(6, int(base_size))

        # 1. 외곽 발광 다이아몬드 (이중 네온 청록 테두리)
        pico2d.draw_line(ix, iy + isize, ix + isize, iy, r=0, g=255, b=255)
        pico2d.draw_line(ix + isize, iy, ix, iy - isize, r=0, g=255, b=255)
        pico2d.draw_line(ix, iy - isize, ix - isize, iy, r=0, g=255, b=255)
        pico2d.draw_line(ix - isize, iy, ix, iy + isize, r=0, g=255, b=255)

        # 2. 내부 채움 그라데이션 및 백색 코어 (Luminous Core)
        for s in range(1, isize):
            ratio = s / isize
            if ratio < 0.4:
                r, g, b = 255, 255, 255
            else:
                r = int(50 * (1.0 - ratio))
                g = 255
                b = 255
            pico2d.draw_line(ix, iy + s, ix + s, iy, r=r, g=g, b=b)
            pico2d.draw_line(ix + s, iy, ix, iy - s, r=r, g=g, b=b)
            pico2d.draw_line(ix, iy - s, ix - s, iy, r=r, g=g, b=b)
            pico2d.draw_line(ix - s, iy, ix, iy + s, r=r, g=g, b=b)

        # 3. 중앙 단도 슬릿 (어두운 실루엣 크로스 슬래시)
        slit_h = max(3, isize - 4)
        pico2d.draw_line(ix, iy - slit_h, ix, iy + slit_h, r=15, g=30, b=45)
        pico2d.draw_line(ix - 1, iy - slit_h + 1, ix - 1, iy + slit_h - 1, r=15, g=30, b=45)
        pico2d.draw_line(ix - 4, iy + 1, ix + 4, iy + 1, r=15, g=30, b=45)

        # 4. 하단 유도 화살표 / 셰브론 (▼) - 적 머리를 직접 가리킴
        arrow_y = iy - isize - 3
        pico2d.draw_line(ix - 5, arrow_y, ix, arrow_y - 5, r=0, g=255, b=255)
        pico2d.draw_line(ix + 5, arrow_y, ix, arrow_y - 5, r=0, g=255, b=255)
        pico2d.draw_line(ix - 5, arrow_y + 1, ix, arrow_y - 4, r=0, g=255, b=255)
        pico2d.draw_line(ix + 5, arrow_y + 1, ix, arrow_y - 4, r=0, g=255, b=255)

        # 5. 좌우 날개 브래킷 ( < ◆ > )
        wing_dist = isize + 5
        pico2d.draw_line(ix - wing_dist - 4, iy, ix - wing_dist, iy + 4, r=0, g=255, b=255)
        pico2d.draw_line(ix - wing_dist - 4, iy, ix - wing_dist, iy - 4, r=0, g=255, b=255)
        pico2d.draw_line(ix + wing_dist + 4, iy, ix + wing_dist, iy + 4, r=0, g=255, b=255)
        pico2d.draw_line(ix + wing_dist + 4, iy, ix + wing_dist, iy - 4, r=0, g=255, b=255)

    def _draw_targeting_brackets(self, cx: float, cy: float, offset: int, blen: int, r: int, g: int, b: int) -> None:
        """타겟팅 코너 브래킷 [ ] 렌더링"""
        ix, iy = int(cx), int(cy)
        # Top-Left [
        pico2d.draw_line(ix - offset, iy + offset - blen, ix - offset, iy + offset, r=r, g=g, b=b)
        pico2d.draw_line(ix - offset, iy + offset, ix - offset + blen, iy + offset, r=r, g=g, b=b)
        # Top-Right ]
        pico2d.draw_line(ix + offset - blen, iy + offset, ix + offset, iy + offset, r=r, g=g, b=b)
        pico2d.draw_line(ix + offset, iy + offset, ix + offset, iy + offset - blen, r=r, g=g, b=b)
        # Bottom-Left [
        pico2d.draw_line(ix - offset, iy - offset + blen, ix - offset, iy - offset, r=r, g=g, b=b)
        pico2d.draw_line(ix - offset, iy - offset, ix - offset + blen, iy - offset, r=r, g=g, b=b)
        # Bottom-Right ]
        pico2d.draw_line(ix + offset - blen, iy - offset, ix + offset, iy - offset, r=r, g=g, b=b)
        pico2d.draw_line(ix + offset, iy - offset, ix + offset, iy - offset + blen, r=r, g=g, b=b)

    def _draw_dash_aim_preview(self) -> None:
        """돌진 타겟 호버 시 박힌 수리검 방향 기준 진입 지점 및 관통 도착 예상 궤적 시각화"""
        if self.target is None or getattr(self.target, 'is_dead', False):
            return

        used_shuriken_dir = False
        if self.embedded_shurikens:
            last_s = self.embedded_shurikens[-1]
            s_dx = float(getattr(last_s, 'dir_x', 0.0))
            s_dy = float(getattr(last_s, 'dir_y', 0.0))
            s_dist = math.hypot(s_dx, s_dy)
            if s_dist > 1e-5:
                dash_dir_x = s_dx / s_dist
                dash_dir_y = s_dy / s_dist
                used_shuriken_dir = True

        if not used_shuriken_dir:
            to_x = self.x - self.target.x
            to_y = self.y - self.target.y
            dist = math.hypot(to_x, to_y)
            if dist <= 1e-4:
                return
            dash_dir_x = to_x / dist
            dash_dir_y = to_y / dist

        dash_dist = getattr(self.target, 'dash_distance', config.PLAYER_DASH_DISTANCE)
        p_radius = getattr(self.target, 'radius', config.PLAYER_RADIUS)
        entry_offset = (self.radius + 18.0) if used_shuriken_dir else 0.0
        entry_x = max(p_radius, min(config.CANVAS_WIDTH - p_radius, self.x - dash_dir_x * entry_offset))
        entry_y = max(p_radius, min(config.CANVAS_HEIGHT - p_radius, self.y - dash_dir_y * entry_offset))

        dest_x = int(max(p_radius, min(config.CANVAS_WIDTH - p_radius, entry_x + dash_dir_x * dash_dist)))
        dest_y = int(max(p_radius, min(config.CANVAS_HEIGHT - p_radius, entry_y + dash_dir_y * dash_dist)))

        # 1. 진입 지점 -> 관통 도착 지점 일섬 궤적 Ray Line (Bright Cyan)
        pico2d.draw_line(int(entry_x), int(entry_y), dest_x, dest_y, r=0, g=255, b=255)

        # 3. 도착 지점 다이아몬드 랜딩 마커
        r_m = 6
        pico2d.draw_line(dest_x, dest_y + r_m, dest_x + r_m, dest_y, r=0, g=255, b=255)
        pico2d.draw_line(dest_x + r_m, dest_y, dest_x, dest_y - r_m, r=0, g=255, b=255)
        pico2d.draw_line(dest_x, dest_y - r_m, dest_x - r_m, dest_y, r=0, g=255, b=255)
        pico2d.draw_line(dest_x - r_m, dest_y, dest_x, dest_y + r_m, r=0, g=255, b=255)

    def draw(self) -> None:
        """적 본체, 접촉 그림자, 락온 브래킷, 스택 및 처형 마커 렌더링"""
        if self.is_dead:
            death_img = image_manager.get_image('death_ink')
            if death_img is not None:
                death_img.draw(int(self.x), int(self.y - 8), death_img.w, death_img.h)
            else:
                ix, iy, ir = int(self.x), int(self.y), int(self.radius)
                pico2d.draw_rectangle(ix - ir, iy - ir, ix + ir, iy + ir, r=70, g=70, b=80)
                pico2d.draw_line(ix - ir, iy - ir, ix + ir, iy + ir, r=70, g=70, b=80)
                pico2d.draw_line(ix - ir, iy + ir, ix + ir, iy - ir, r=70, g=70, b=80)
            return

        # 0. 발밑 접촉 그림자 (Drop Shadow)
        shadow_img = image_manager.get_image('shadow')
        if shadow_img is not None:
            shadow_w = 60 if getattr(self, 'enemy_type', '') == 'shielder' else 50
            shadow_img.draw(int(self.x), int(self.y - 33), shadow_w, 20)

        # 1. 적 본체 렌더링 (수묵 스프라이트 우선, 미등록 아키타입/미로드 시 붉은 사각형 폴백)
        left = int(self.x - self.radius)
        bottom = int(self.y - self.radius)
        right = int(self.x + self.radius)
        top = int(self.y + self.radius)

        sprite_key = {
            'chaser': 'enemy_chaser',
            'sniper': 'enemy_sniper',
        }.get(getattr(self, 'enemy_type', ''))
        chaser_sheet = image_manager.get_image('enemy_chaser_sheet') if getattr(self, 'enemy_type', '') == 'chaser' else None
        sniper_sheet = image_manager.get_image('enemy_sniper_sheet') if getattr(self, 'enemy_type', '') == 'sniper' else None
        shielder_sheet = image_manager.get_image('enemy_shielder_sheet') if getattr(self, 'enemy_type', '') == 'shielder' else None
        active_sheet = chaser_sheet or sniper_sheet or shielder_sheet
        sprite_img = active_sheet or (image_manager.get_image(sprite_key) if sprite_key else None)
        if chaser_sheet is not None:
            flip = 'h' if self.dir_x < 0.0 else ''
            c_state = getattr(self, 'chaser_state', 0)
            if c_state == getattr(self, 'STATE_WINDUP', 1):
                prog = 1.0 - max(0.0, min(1.0, getattr(self, 'state_timer', 0.0) / max(1e-5, getattr(self, 'windup_duration', 0.22))))
                frame_idx = 4 + min(1, int(prog * 2.0))
            elif c_state == getattr(self, 'STATE_STRIKE', 2):
                prog = 1.0 - max(0.0, min(1.0, getattr(self, 'state_timer', 0.0) / max(1e-5, getattr(self, 'attack_duration', 0.12))))
                frame_idx = 6 + min(1, int(prog * 2.0))
            else:
                frame_idx = int(getattr(self, '_anim_time', 0.0) * 10.0) % 4
            col = frame_idx % 4
            row_bottom = (1 - (frame_idx // 4)) * 64
            draw_sz = int(round(64 * config.PIXEL_SCALE))
            chaser_sheet.clip_composite_draw(col * 64, row_bottom, 64, 64, 0.0, flip, int(self.x), int(self.y), draw_sz, draw_sz)
        elif sniper_sheet is not None:
            flip = 'h' if self.dir_x < 0.0 else ''
            s_state = getattr(self, 'sniper_state', 0)
            if s_state == getattr(self, 'STATE_AIMING', 1):
                frame_idx = 4
            elif s_state == getattr(self, 'STATE_LOCKED', 2):
                frame_idx = 5
            else:
                elapsed_cd = getattr(self, 'cooldown_duration', 1.6) - getattr(self, 'state_timer', 1.6)
                if 0.0 <= elapsed_cd < 0.22:
                    frame_idx = 6 if elapsed_cd < 0.11 else 7
                else:
                    frame_idx = int(getattr(self, '_anim_time', 0.0) * 6.0) % 4
            col = frame_idx % 4
            row_bottom = (1 - (frame_idx // 4)) * 64
            draw_sz = int(round(64 * config.PIXEL_SCALE))
            sniper_sheet.clip_composite_draw(col * 64, row_bottom, 64, 64, 0.0, flip, int(self.x), int(self.y), draw_sz, draw_sz)
        elif shielder_sheet is not None:
            flip = 'h' if self.dir_x < 0.0 else ''
            if getattr(self, 'shield_flash_timer', 0.0) > 0.0:
                frame_idx = 4 if self.shield_flash_timer > 0.08 else 5
            else:
                frame_idx = int(getattr(self, '_anim_time', 0.0) * 5.0) % 4
            col = frame_idx % 4
            row_bottom = (1 - (frame_idx // 4)) * 64
            draw_sz = int(round(64 * config.PIXEL_SCALE))
            shielder_sheet.clip_composite_draw(col * 64, row_bottom, 64, 64, 0.0, flip, int(self.x), int(self.y), draw_sz, draw_sz)
        elif sprite_img is not None:
            flip = 'h' if self.dir_x < 0.0 else ''
            target_h = 72.0
            scale = target_h / max(1, sprite_img.h)
            draw_w = max(1, int(round(sprite_img.w * scale)))
            draw_h = int(target_h)
            sprite_img.composite_draw(0.0, flip, int(self.x), int(self.y), draw_w, draw_h)
        else:
            pico2d.draw_rectangle(left, bottom, right, top, r=230, g=65, b=65)

        # 2. 마우스 커서 호버 시 타겟 하이라이트 (깔끔한 코너 브래킷 [ ] + 관통 Ray Line)
        if self.is_hovered:
            is_bt = (self.target is not None and getattr(self.target, 'state', None) == 3)
            if self.is_dash_target:
                br, bg, bb = (255, 220, 50) if is_bt else (0, 255, 255)
                self._draw_targeting_brackets(self.x, self.y, offset=int(self.radius + 14.0), blen=9, r=br, g=bg, b=bb)
                self._draw_dash_aim_preview()
            else:
                self._draw_targeting_brackets(self.x, self.y, offset=int(self.radius + 10.0), blen=7, r=190, g=190, b=190)

        # 3. 피격 섬광/베기 이펙트 (Hit Flash)
        if self.hit_flash_timer > 0.0:
            flash_r = int(self.radius + 8.0)
            pico2d.draw_line(int(self.x - flash_r), int(self.y - flash_r), int(self.x + flash_r), int(self.y + flash_r), r=0, g=255, b=255)

        # 4. 시선 방향 벡터(F) 표시선 (스프라이트 없는 폴백/방패병에게만 유지)
        if sprite_img is None:
            look_x = int(self.x + self.dir_x * (self.radius + 14.0))
            look_y = int(self.y + self.dir_y * (self.radius + 14.0))
            pico2d.draw_line(int(self.x), int(self.y), look_x, look_y, r=255, g=190, b=60)

        # 5. 표식 스택 표시 (스프라이트 상단에 겹치지 않게 오프셋 조정)
        base_y = self.y + (38.0 if sprite_img is not None else self.radius + 10.0)
        if self.stack_count > 0:
            stack_spacing = 9.0
            stack_span = (self.stack_count - 1) * stack_spacing
            stack_start_x = self.x - stack_span / 2.0
            for i in range(self.stack_count):
                sx = int(stack_start_x + i * stack_spacing)
                pico2d.draw_rectangle(sx - 2, int(base_y - 2), sx + 2, int(base_y + 2), r=255, g=220, b=50, filled=True)

        # 6. 처형 가능 상태 마커 렌더링 (수리검 표식 부착 시 즉시 점등)
        if self.is_executable_by_dash:
            marker_y = base_y + (20.0 if self.stack_count > 0 else 12.0)
            self._draw_execution_marker(self.x, marker_y)


class Shielder(Enemy):
    """
    방패병 (Shielder) 아키타입 클래스 (PRD 4절, 5주차).
    - 전방(시선 방향 180도)으로 견고한 물리 방패를 들고 있는 중갑 탱커 몬스터.
    - 정면(F · V <= 0)에서 날아오는 수리검을 100% 가드하며 도탄(반사)시킴 (피해 0, 탄창 미귀속).
    - 수리검이 3회 반사를 모두 채우면 즉시 플레이어에게 복귀.
    - 오직 벽이나 기둥을 이용한 반사 투척으로 배후(F · V > 0)를 노려야만 일격 처형 마커가 점등됨.
    - 플레이어를 향해 묵직하게 전진(SHIELDER_MOVE_SPEED)하며 압박함.
    """
    STATE_GUARD: int    = 0
    STATE_WINDUP: int   = 1
    STATE_BASH: int     = 2
    STATE_COOLDOWN: int = 3

    def __init__(
        self,
        x: float,
        y: float,
        dir_x: float = -1.0,
        dir_y: float = 0.0,
        target: Any = None,
        max_hp: float = config.SHIELDER_MAX_HP,
    ) -> None:
        super().__init__(x=x, y=y, dir_x=dir_x, dir_y=dir_y, target=target, max_hp=max_hp)
        self.radius: float = config.SHIELDER_RADIUS
        self.move_speed: float = config.SHIELDER_MOVE_SPEED
        self.turn_rate: float = config.SHIELDER_TURN_RATE
        self.shield_flash_timer: float = 0.0
        self.enemy_type: str = "shielder"
        self.shielder_state: int = self.STATE_GUARD
        self.state_timer: float = 0.0
        self.attack_hit_done: bool = False

    def _is_clear(self, px: float, py: float) -> bool:
        """좌표가 아레나 내부이며 모든 장애물과 충분한 여유를 두고 떨어져 있는지 검사합니다."""
        pad = self.radius + 6.0
        if px < pad or px > config.CANVAS_WIDTH - pad or py < pad or py > config.CANVAS_HEIGHT - pad:
            return False
        for obs in game_world.world[game_world.LAYER_OBSTACLE]:
            if (obs.left - pad) <= px <= (obs.right + pad) and (obs.bottom - pad) <= py <= (obs.top + pad):
                return False
        return True

    def _first_blocking_obs(self, x1: float, y1: float, x2: float, y2: float, pad: float) -> Any:
        """선분 (x1, y1) -> (x2, y2)를 가장 먼저 가로막는 장애물을 반환합니다."""
        blocking = None
        min_t = float('inf')
        for obs in game_world.world[game_world.LAYER_OBSTACLE]:
            hit, t = segment_intersects_aabb(
                x1, y1, x2, y2,
                obs.left - pad, obs.right + pad,
                obs.bottom - pad, obs.top + pad,
            )
            if hit and 0.0 <= t < min_t:
                min_t = t
                blocking = obs
        return blocking

    def _compute_guard_goal(self, protected_ally: Any) -> tuple[float, float]:
        """
        보호 대상(Sniper 등)과 플레이어 사이의 벽/기둥 배치를 고려해 최적 호위 위치를 산출합니다.
        - 아군-플레이어 사이가 뚫려 있으면: 기존 부채꼴(Arc) 호위 슬롯 위치 반환
        - 아군-플레이어 사이에 벽이 있고 방패병이 플레이어 쪽(방패병-벽-저격병)에 있으면:
          벽을 등지고 플레이어의 우회 사선(벽 모서리 측면)을 막거나 플레이어를 직접 압박할 위치 반환
        """
        to_p_x = self.target.x - protected_ally.x
        to_p_y = self.target.y - protected_ally.y
        p_dist = math.hypot(to_p_x, to_p_y)
        if p_dist <= 1.0:
            return self.x, self.y

        dir_to_p_x = to_p_x / p_dist
        dir_to_p_y = to_p_y / p_dist

        cohort = [
            e for e in game_world.world[game_world.LAYER_ENEMY]
            if getattr(e, 'enemy_type', '') == 'shielder' and not getattr(e, 'is_dead', False)
        ]
        cohort.sort(key=lambda s: id(s))
        total_cohort = len(cohort)
        my_idx = cohort.index(self) if self in cohort else 0

        tx = -dir_to_p_y
        ty = dir_to_p_x
        if total_cohort <= 1:
            slot_offset = 0.0
        elif total_cohort == 2:
            slot_offset = -36.0 if my_idx == 0 else 36.0
        else:
            slot_offset = (my_idx - (total_cohort - 1) / 2.0) * 44.0

        guard_offset = min(110.0, p_dist * 0.45)
        center_x = protected_ally.x + dir_to_p_x * guard_offset
        center_y = protected_ally.y + dir_to_p_y * guard_offset
        arc_pullback = 8.0 if abs(slot_offset) > 0.0 else 0.0
        ideal_x = center_x + tx * slot_offset - dir_to_p_x * arc_pullback
        ideal_y = center_y + ty * slot_offset - dir_to_p_y * arc_pullback

        pad = self.radius + 4.0
        wall_obs = self._first_blocking_obs(protected_ally.x, protected_ally.y, self.target.x, self.target.y, pad)
        if wall_obs is None and self._is_clear(ideal_x, ideal_y):
            if self._first_blocking_obs(self.x, self.y, ideal_x, ideal_y, pad) is None:
                return ideal_x, ideal_y

        # 벽이 아군과 플레이어를 가리고 있거나 이상적 호위점이 막힌 경우:
        # 방패병이 벽의 플레이어 쪽(방패병-벽-저격병)에 있다면 벽을 뚫고 저격병 쪽으로 가려 하지 않고
        # 플레이어의 우회 모서리(Flank)를 막는 위치로 전환
        obs = wall_obs or self._first_blocking_obs(self.x, self.y, ideal_x, ideal_y, pad)
        if obs is not None:
            clearance = self.radius + 24.0
            # 벽의 4개 모서리 후보 중 장애물/화면 밖이 아닌 곳만 선택
            corners = [
                (obs.left - clearance, obs.top + clearance),
                (obs.right + clearance, obs.top + clearance),
                (obs.left - clearance, obs.bottom - clearance),
                (obs.right + clearance, obs.bottom - clearance),
            ]
            valid_corners = [c for c in corners if self._is_clear(c[0], c[1])]
            if valid_corners:
                # 플레이어와 방패병의 가중 합 거리가 가장 짧은 유효 우회 거점 선택
                # (방패병-벽-저격병 구도에서는 플레이어 쪽 모서리를 선점해 우회 사격을 차단)
                best_corner = min(
                    valid_corners,
                    key=lambda c: math.hypot(c[0] - self.target.x, c[1] - self.target.y) * 0.65
                    + math.hypot(c[0] - self.x, c[1] - self.y) * 0.35,
                )
                return best_corner

        if self._is_clear(ideal_x, ideal_y):
            return ideal_x, ideal_y
        return self.target.x, self.target.y

    def update(self, scaled_dt: float, unscaled_dt: float) -> None:
        """방패병 상태 업데이트: 시선 회전, 아군 호위/단독 압박, 근접 방패 강타"""
        if self.shield_flash_timer > 0.0:
            self.shield_flash_timer = max(0.0, self.shield_flash_timer - unscaled_dt)

        super().update(scaled_dt, unscaled_dt)

        if self.is_dead:
            return

        if self.target is not None and not getattr(self.target, 'is_dead', False):
            to_p_x = self.target.x - self.x
            to_p_y = self.target.y - self.y
            dist_to_player = math.hypot(to_p_x, to_p_y)
            target_rad = getattr(self.target, 'radius', 20.0)

            if self.shielder_state == self.STATE_WINDUP:
                self.state_timer -= scaled_dt
                if self.state_timer <= 0.0:
                    self.shielder_state = self.STATE_BASH
                    self.state_timer = config.SHIELDER_BASH_DURATION
                    self.attack_hit_done = False

            elif self.shielder_state == self.STATE_BASH:
                bash_speed = self.move_speed * 2.5
                self.x += self.dir_x * bash_speed * scaled_dt
                self.y += self.dir_y * bash_speed * scaled_dt

                if not self.attack_hit_done:
                    if dist_to_player <= self.radius + target_rad + 14.0:
                        self.target.take_damage(config.SHIELDER_ATTACK_DAMAGE)
                        self.attack_hit_done = True

                self.state_timer -= scaled_dt
                if self.state_timer <= 0.0:
                    self.shielder_state = self.STATE_COOLDOWN
                    self.state_timer = config.SHIELDER_ATTACK_COOLDOWN

            else:
                if self.shielder_state == self.STATE_COOLDOWN:
                    self.state_timer -= scaled_dt
                    if self.state_timer <= 0.0:
                        self.shielder_state = self.STATE_GUARD

                speed_mult = 0.4 if self.shielder_state == self.STATE_COOLDOWN else 1.0

                # 1. 보호할 아군(특히 Sniper) 탐색
                protected_ally = None
                min_dist_to_ally = float('inf')

                for enemy in game_world.world[game_world.LAYER_ENEMY]:
                    if enemy is self or getattr(enemy, 'is_dead', False) or getattr(enemy, 'hp', 0.0) <= 0.0:
                        continue
                    if getattr(enemy, 'enemy_type', '') == 'sniper':
                        protected_ally = enemy
                        break
                    d = math.hypot(enemy.x - self.x, enemy.y - self.y)
                    if d < min_dist_to_ally:
                        min_dist_to_ally = d
                        protected_ally = enemy

                if protected_ally is not None:
                    goal_x, goal_y = self._compute_guard_goal(protected_ally)
                    if self._first_blocking_obs(self.x, self.y, goal_x, goal_y, self.radius + 4.0) is not None:
                        wp = pathfinding.get_next_waypoint(self.x, self.y, lookahead=2)
                        if wp is not None:
                            goal_x, goal_y = wp
                    move_dx = goal_x - self.x
                    move_dy = goal_y - self.y
                    move_dist = math.hypot(move_dx, move_dy)

                    if move_dist > 4.0:
                        self.x += (move_dx / move_dist) * self.move_speed * speed_mult * scaled_dt
                        self.y += (move_dy / move_dist) * self.move_speed * speed_mult * scaled_dt
                else:
                    # 아군이 없을 때: 단독 플레이어 압박 모드 (플로우 필드 길찾기 우선)
                    blocking_obs = self._first_blocking_obs(
                        self.x, self.y, self.target.x, self.target.y, self.radius + 4.0
                    )
                    if blocking_obs is not None:
                        wp = pathfinding.get_next_waypoint(self.x, self.y, lookahead=2)
                        if wp is not None:
                            gx, gy = wp
                        else:
                            clearance = self.radius + 24.0
                            corners = [
                                (blocking_obs.left - clearance, blocking_obs.top + clearance),
                                (blocking_obs.right + clearance, blocking_obs.top + clearance),
                                (blocking_obs.left - clearance, blocking_obs.bottom - clearance),
                                (blocking_obs.right + clearance, blocking_obs.bottom - clearance),
                            ]
                            valid = [c for c in corners if self._is_clear(c[0], c[1])]
                            gx, gy = min(
                                valid,
                                key=lambda c: math.hypot(c[0] - self.x, c[1] - self.y)
                                + math.hypot(self.target.x - c[0], self.target.y - c[1]),
                            ) if valid else (self.target.x, self.target.y)
                        mdx, mdy = gx - self.x, gy - self.y
                        md = math.hypot(mdx, mdy)
                        if md > 4.0:
                            self.x += (mdx / md) * self.move_speed * speed_mult * scaled_dt
                            self.y += (mdy / md) * self.move_speed * speed_mult * scaled_dt
                    else:
                        min_stop_dist = self.radius + target_rad + 10.0
                        if dist_to_player > min_stop_dist:
                            self.x += self.dir_x * self.move_speed * speed_mult * scaled_dt
                            self.y += self.dir_y * self.move_speed * speed_mult * scaled_dt

                # 근접 사거리 진입 시 방패 강타(WINDUP) 개시 (아군 유무 무관, 사선 차단 없을 때)
                if self.shielder_state == self.STATE_GUARD and dist_to_player <= config.SHIELDER_ATTACK_RANGE:
                    if self._first_blocking_obs(self.x, self.y, self.target.x, self.target.y, 4.0) is None:
                        self.shielder_state = self.STATE_WINDUP
                        self.state_timer = config.SHIELDER_WINDUP_DURATION

            # 화면 경계 이탈 방지
            self.x = max(self.radius, min(config.CANVAS_WIDTH - self.radius, self.x))
            self.y = max(self.radius, min(config.CANVAS_HEIGHT - self.radius, self.y))
        self._anim_time = getattr(self, '_anim_time', 0.0) + scaled_dt

    def resolve_shuriken_collision(self, shuriken: Any) -> bool:
        """
        방패병 전용 수리검 충돌 및 방패 방어/도탄 판정 (PRD 4절).
        1. 배후 피격 (dot > 0.0):
           - 방패를 우회하여 등 뒤를 찌름 -> 처형 확정(is_executable = True) 및 수리검 귀속.
        2. 정면 피격 (dot <= 0.0):
           - 방패에 적중 -> 데미지 0 무효화, 수리검 미귀속, 방패 법선 기준 수리검 반사(도탄)!
           - 반사 카운트 증가 및 3회 누적 시 자동 복귀.
        """
        if self.is_dead or shuriken.state != STATE_FLYING or self.hp <= 0.0:
            return False

        distance = math.hypot(shuriken.x - self.x, shuriken.y - self.y)
        if distance > self.radius + shuriken.radius:
            return False

        dot = self.dir_x * shuriken.dir_x + self.dir_y * shuriken.dir_y

        if dot > 0.0:
            # === 배후 피격: 방패를 뚫고 등 뒤 적중 (처형 활성화) ===
            self.is_executable = True
            self.hit_flash_timer = 0.12
            self.attach_shuriken(shuriken)
            sound_manager.play_sfx('sfx_hit')

            return True

        else:
            # === 정면 피격: 방패 가드 및 도탄 반사 (Shield Ricochet) ===
            # 방패 표면 법선 벡터 n = (self.dir_x, self.dir_y)
            # 입사각 = 반사각 반사 벡터: V_reflect = V - 2 * (V · n) * n
            new_vx = shuriken.dir_x - 2.0 * dot * self.dir_x
            new_vy = shuriken.dir_y - 2.0 * dot * self.dir_y
            v_len = math.hypot(new_vx, new_vy)
            if v_len > 0.0:
                shuriken.dir_x = new_vx / v_len
                shuriken.dir_y = new_vy / v_len

            # 수리검이 방패 안쪽으로 파고들지 않도록 방패 앞쪽으로 위치 보정
            push_dist = self.radius + shuriken.radius + 4.0
            shuriken.x = self.x + self.dir_x * push_dist
            shuriken.y = self.y + self.dir_y * push_dist

            # 도탄 카운트 증가 및 상한 도달 시 즉시 탄창 회수
            shuriken.bounce_count += 1
            if shuriken.bounce_count >= shuriken.max_bounce:
                shuriken.return_to_magazine()

            # 방패 피격 이펙트 (황금색/백색 불꽃 섬광 및 약한 화면 진동)
            self.shield_flash_timer = 0.15
            game_framework.start_screen_shake(4.0, 0.08)
            sound_manager.play_sfx('sfx_ricochet')

            return True

    def draw(self) -> None:
        """방패병 렌더링: 본체와 분리된 오니 방패를 360도 방어 방향에 맞춰 회전·깊이 정렬 렌더링"""
        shield_img = image_manager.get_image('shielder_shield_flash' if self.shield_flash_timer > 0.0 else 'shielder_shield')

        def draw_rotated_shield() -> None:
            if shield_img is None:
                return
            sx = int(self.x + self.dir_x * (self.radius + 4.0))
            sy = int(self.y + self.dir_y * (self.radius + 4.0) - 2.0)
            if self.dir_x >= 0.0:
                flip = ''
                angle = math.atan2(self.dir_y, self.dir_x)
            else:
                flip = 'h'
                angle = -math.atan2(self.dir_y, -self.dir_x)
            shield_img.composite_draw(angle, flip, sx, sy, shield_img.w, shield_img.h)

        # 위쪽(dir_y > 0.35)을 바라볼 때는 방패가 본체 뒤로 들어가도록 Y-정렬
        if not self.is_dead and shield_img is not None and self.dir_y > 0.35:
            draw_rotated_shield()

        super().draw()

        if self.is_dead:
            return
        if self.shielder_state in (self.STATE_WINDUP, self.STATE_BASH):
            tx, ty = -self.dir_y, self.dir_x
            reach = self.radius + (18.0 if self.shielder_state == self.STATE_WINDUP else 30.0)
            arc_r, arc_g, arc_b = (255, 200, 60) if self.shielder_state == self.STATE_WINDUP else (255, 95, 70)
            cx = self.x + self.dir_x * reach
            cy = self.y + self.dir_y * reach
            lx, ly = int(cx - tx * 24.0 - self.dir_x * 6.0), int(cy - ty * 24.0 - self.dir_y * 6.0)
            mx, my = int(cx + self.dir_x * 6.0), int(cy + self.dir_y * 6.0)
            rx, ry = int(cx + tx * 24.0 - self.dir_x * 6.0), int(cy + ty * 24.0 - self.dir_y * 6.0)
            pico2d.draw_line(lx, ly, mx, my, r=arc_r, g=arc_g, b=arc_b)
            pico2d.draw_line(mx, my, rx, ry, r=arc_r, g=arc_g, b=arc_b)
        if shield_img is not None:
            if self.dir_y <= 0.35:
                draw_rotated_shield()
            return

        # 전방 방패 (Convex Tower Shield) 렌더링
        shield_offset = self.radius + 4.0
        sx = self.x + self.dir_x * shield_offset
        sy = self.y + self.dir_y * shield_offset

        # 방패 접선(Tangent) 단위 벡터
        tx = -self.dir_y
        ty = self.dir_x

        half_w = self.radius * 1.25  # 방패 날개 길이 (총 폭 약 60px)
        curv = 5.0                   # 중앙 돌출 곡률

        # 방패 3개 정점: 좌측 팁, 중앙 크레스트, 우측 팁
        p_left_x = int(sx - tx * half_w - self.dir_x * curv)
        p_left_y = int(sy - ty * half_w - self.dir_y * curv)
        p_mid_x  = int(sx + self.dir_x * curv)
        p_mid_y  = int(sy + self.dir_y * curv)
        p_right_x = int(sx + tx * half_w - self.dir_x * curv)
        p_right_y = int(sy + ty * half_w - self.dir_y * curv)

        # 색상 설정 (방패 가드 시 황금색 섬광, 평상시 묵직한 청록/스틸)
        if self.shield_flash_timer > 0.0:
            sr, sg, sb = 255, 240, 100
        else:
            sr, sg, sb = 0, 220, 255

        # 1. 방패 메인 전면 라인 (두껍게 다중 라인 드로우)
        for offset in (-1, 0, 1):
            ox = int(self.dir_x * offset)
            oy = int(self.dir_y * offset)
            pico2d.draw_line(p_left_x + ox, p_left_y + oy, p_mid_x + ox, p_mid_y + oy, r=sr, g=sg, b=sb)
            pico2d.draw_line(p_mid_x + ox, p_mid_y + oy, p_right_x + ox, p_right_y + oy, r=sr, g=sg, b=sb)

        # 2. 방패 양 끝단 가드 브래킷
        pico2d.draw_rectangle(p_left_x - 2, p_left_y - 2, p_left_x + 2, p_left_y + 2, r=sr, g=sg, b=sb, filled=True)
        pico2d.draw_rectangle(p_right_x - 2, p_right_y - 2, p_right_x + 2, p_right_y + 2, r=sr, g=sg, b=sb, filled=True)

        # 3. 방패 중앙 보강 코어 리벳
        pico2d.draw_rectangle(p_mid_x - 2, p_mid_y - 2, p_mid_x + 2, p_mid_y + 2, r=255, g=255, b=255, filled=True)


class SniperBullet:
    """
    원거리 저격병이 발사하는 초고속 저격 탄환 엔티티.
    - LAYER_PROJECTILE 에 등록되어 직선 비행.
    - 불릿타임 중에는 scaled_dt에 의해 0.1배속으로 슬로우모션 연출.
    - 플레이어 피격 시 데미지 부여 (주의: 구르기 무적 없음! 닿으면 무조건 피격).
    - 장애물(기둥) 또는 화면 외벽 충돌 시 즉시 소멸.
    """
    def __init__(
        self,
        x: float,
        y: float,
        dir_x: float,
        dir_y: float,
        speed: float = config.SNIPER_BULLET_SPEED,
        damage: float = config.SNIPER_BULLET_DAMAGE,
        radius: float = config.SNIPER_BULLET_RADIUS,
    ) -> None:
        self.x: float = x
        self.y: float = y
        length = math.hypot(dir_x, dir_y)
        if length > 0.0:
            self.dir_x: float = dir_x / length
            self.dir_y: float = dir_y / length
        else:
            self.dir_x = 1.0
            self.dir_y = 0.0

        self.speed: float = speed
        self.damage: float = damage
        self.radius: float = radius
        self.is_active: bool = True

    def update(self, scaled_dt: float, unscaled_dt: float) -> None:
        if not self.is_active:
            return

        self.x += self.dir_x * self.speed * scaled_dt
        self.y += self.dir_y * self.speed * scaled_dt

        # 화면 외곽 충돌 시 소멸
        if (
            self.x < -30.0
            or self.x > config.CANVAS_WIDTH + 30.0
            or self.y < -30.0
            or self.y > config.CANVAS_HEIGHT + 30.0
        ):
            self.destroy()

    def destroy(self) -> None:
        if self.is_active:
            self.is_active = False
            game_world.remove_object(self)

    def draw(self) -> None:
        if not self.is_active:
            return
        ix = int(self.x)
        iy = int(self.y)
        ir = int(self.radius)

        arrow_img = image_manager.get_image('sniper_arrow')
        if arrow_img is not None:
            angle = math.atan2(self.dir_y, self.dir_x)
            arrow_img.composite_draw(angle, '', ix, iy, 36, 18)
            return

        # 폴백: 고속 붉은색 예광탄(Tracer) 시각화 (진홍색 헤드 + 주황 잔상 꼬리선)
        tail_len = 28.0
        tail_x = int(self.x - self.dir_x * tail_len)
        tail_y = int(self.y - self.dir_y * tail_len)

        pico2d.draw_line(tail_x, tail_y, ix, iy, r=255, g=60, b=40)
        pico2d.draw_line(tail_x, tail_y + 1, ix, iy + 1, r=255, g=120, b=50)
        pico2d.draw_line(tail_x, tail_y - 1, ix, iy - 1, r=255, g=120, b=50)

        pico2d.draw_rectangle(ix - ir, iy - ir, ix + ir, iy + ir, r=255, g=30, b=30, filled=True)
        pico2d.draw_rectangle(ix - 2, iy - 2, ix + 2, iy + 2, r=255, g=255, b=200, filled=True)


class Sniper(Enemy):
    """
    원거리 저격병 (Sniper) 아키타입 클래스 (PRD 4절, 5주차).
    - 후방 화력 지원형 유리 대포(Glass Cannon) 몬스터 (낮은 체력 60 HP).
    - 플레이어를 향해 붉은색 조준 레이저를 충전(Aiming)합니다.
    - 발사 직전 사선을 고정(Locked Telegraph)하여 플레이어에게 물리 공간 회피(WASD / 구르기 가속) 기회를 제공합니다.
    - 고정 시간 만료 시 고속 저격 탄환(SniperBullet)을 발사합니다.
    - 플레이어가 너무 가까이 접근하면 거리를 벌리며 후퇴(Kiting)합니다.
    """
    STATE_COOLDOWN: int = 0  # 사격 후 쿨다운 대기
    STATE_AIMING: int   = 1  # 레이저로 플레이어 추적 조준 중
    STATE_LOCKED: int   = 2  # 사격 직전 사선 고정 (붉은 레이저 강렬 발광)

    def __init__(
        self,
        x: float,
        y: float,
        dir_x: float = -1.0,
        dir_y: float = 0.0,
        target: Any = None,
        max_hp: float = config.SNIPER_MAX_HP,
    ) -> None:
        super().__init__(x=x, y=y, dir_x=dir_x, dir_y=dir_y, target=target, max_hp=max_hp)
        self.radius: float = config.SNIPER_RADIUS
        self.turn_rate: float = config.SNIPER_TURN_RATE
        self.enemy_type: str = "sniper"

        # FSM 상태 및 타이머
        self.sniper_state: int = self.STATE_COOLDOWN
        self.state_timer: float = 0.8  # 전투 시작 후 0.8초 뒤 첫 조준 시작
        self.locked_dir_x: float = self.dir_x
        self.locked_dir_y: float = self.dir_y
        self.muzzle_flash_timer: float = 0.0
        self._vantage_target: tuple[float, float] | None = None

    def _find_vantage_point(self) -> tuple[float, float] | None:
        """
        플레이어를 향한 사선이 기둥에 막혀 있을 때, 사선이 트이는 최적 사격 지점을 탐색합니다.
        이미 사선이 열려 있으면 None을 반환합니다.
        """
        if self.target is None:
            return None

        tx, ty = self.target.x, self.target.y
        bullet_pad = config.SNIPER_BULLET_RADIUS + 2.0
        blocking_obs = self._first_blocking_obs(self.x, self.y, tx, ty, bullet_pad)
        if blocking_obs is None:
            self._vantage_target = None
            return None

        # 기존 목표 지점이 여전히 유효하고(벽 가로막힘 없음 + 사선 열림) 도달 가능하면 유지
        if self._vantage_target is not None:
            vx, vy = self._vantage_target
            if (
                self._is_point_clear(vx, vy, self.radius + 8.0)
                and self._first_blocking_obs(self.x, self.y, vx, vy, self.radius + 2.0) is None
                and self._first_blocking_obs(vx, vy, tx, ty, bullet_pad) is None
            ):
                return self._vantage_target
            self._vantage_target = None

        to_x, to_y = tx - self.x, ty - self.y
        dist = math.hypot(to_x, to_y)
        if dist <= 1e-4:
            return None
        px, py = -to_y / dist, to_x / dist  # 사선 기준 좌/우 수직 단위 벡터

        candidates: list[tuple[float, float]] = []
        for offset in (100.0, -100.0, 200.0, -200.0, 300.0, -300.0):
            candidates.append((self.x + px * offset, self.y + py * offset))

        clearance = self.radius + 28.0
        candidates.extend([
            (blocking_obs.left - clearance, blocking_obs.top + clearance),
            (blocking_obs.right + clearance, blocking_obs.top + clearance),
            (blocking_obs.left - clearance, blocking_obs.bottom - clearance),
            (blocking_obs.right + clearance, blocking_obs.bottom - clearance),
        ])

        valid: list[tuple[float, float]] = []
        for cx, cy in candidates:
            if not self._is_point_clear(cx, cy, self.radius + 8.0):
                continue
            # 벽을 뚫고 가야 하는 지점은 제외 (그런 경우는 플로우 필드 길찾기로 문 통과)
            if self._first_blocking_obs(self.x, self.y, cx, cy, self.radius + 2.0) is not None:
                continue
            if self._first_blocking_obs(cx, cy, tx, ty, bullet_pad) is None:
                valid.append((cx, cy))

        if not valid:
            return None

        min_safe = config.SNIPER_MIN_DISTANCE * 0.75

        def _score(pt: tuple[float, float]) -> float:
            d_self = math.hypot(pt[0] - self.x, pt[1] - self.y)
            d_player = math.hypot(pt[0] - tx, pt[1] - ty)
            close_penalty = 400.0 if d_player < min_safe else 0.0
            return d_self + close_penalty

        best = min(valid, key=_score)
        self._vantage_target = best
        return best

    def update(self, scaled_dt: float, unscaled_dt: float) -> None:
        if self.muzzle_flash_timer > 0.0:
            self.muzzle_flash_timer = max(0.0, self.muzzle_flash_timer - unscaled_dt)

        # STATE_LOCKED 상태에서는 플레이어를 향해 시선을 돌리지 않음
        if self.sniper_state == self.STATE_LOCKED:
            if self.hit_flash_timer > 0.0:
                self.hit_flash_timer = max(0.0, self.hit_flash_timer - unscaled_dt)
            for idx, shuriken in enumerate(self.embedded_shurikens):
                ox, oy = self._embedded_offsets[idx]
                shuriken.x = self.x + ox
                shuriken.y = self.y + oy
        else:
            super().update(scaled_dt, unscaled_dt)

        if self.is_dead:
            return

        self._anim_time = getattr(self, '_anim_time', 0.0) + scaled_dt

        # 플레이어와의 거리 계산, 후퇴(Kiting) 및 사선 확보 기동
        if self.target is not None and not getattr(self.target, 'is_dead', False):
            to_x = self.target.x - self.x
            to_y = self.target.y - self.y
            dist = math.hypot(to_x, to_y)

            bullet_pad = config.SNIPER_BULLET_RADIUS + 2.0
            has_los = self._first_blocking_obs(self.x, self.y, self.target.x, self.target.y, bullet_pad) is None

            # 1) 사선이 열린 상태에서 최소 안전거리 이내로 접근하면 반대 방향으로 후퇴
            if has_los and dist < config.SNIPER_MIN_DISTANCE and dist > 1.0:
                away_x = -to_x / dist
                away_y = -to_y / dist
                self.x += away_x * config.SNIPER_KITE_SPEED * scaled_dt
                self.y += away_y * config.SNIPER_KITE_SPEED * scaled_dt
            # 2) 사선 고정 중이 아닐 때 벽/기둥이 사선을 막고 있으면 직행 가능 지점 또는 플로우 필드로 문 통과 추격
            elif not has_los and self.sniper_state != self.STATE_LOCKED:
                vantage = self._find_vantage_point()
                if vantage is None:
                    vantage = pathfinding.get_next_waypoint(self.x, self.y, lookahead=2)
                if vantage is not None:
                    vx, vy = vantage[0] - self.x, vantage[1] - self.y
                    vdist = math.hypot(vx, vy)
                    if vdist > 6.0:
                        self.x += (vx / vdist) * config.SNIPER_REPOSITION_SPEED * scaled_dt
                        self.y += (vy / vdist) * config.SNIPER_REPOSITION_SPEED * scaled_dt

            self.x = max(self.radius, min(config.CANVAS_WIDTH - self.radius, self.x))
            self.y = max(self.radius, min(config.CANVAS_HEIGHT - self.radius, self.y))

            # FSM 상태 전이
            if self.sniper_state == self.STATE_COOLDOWN:
                self.state_timer -= scaled_dt
                if self.state_timer <= 0.0:
                    self.sniper_state = self.STATE_AIMING
                    self.state_timer = config.SNIPER_AIM_DURATION

            elif self.sniper_state == self.STATE_AIMING:
                self.state_timer -= scaled_dt
                if self.state_timer <= 0.0:
                    bullet_pad = config.SNIPER_BULLET_RADIUS + 2.0
                    if self._first_blocking_obs(self.x, self.y, self.target.x, self.target.y, bullet_pad) is None:
                        # 사선 확보 확인 시 사선 고정 상태로 전이
                        self.sniper_state = self.STATE_LOCKED
                        self.state_timer = config.SNIPER_LOCK_DURATION
                        self.locked_dir_x = self.dir_x
                        self.locked_dir_y = self.dir_y
                    else:
                        # 기둥에 막혀 있으면 사선이 열릴 때까지 위치 재조정하며 대기
                        self.state_timer = 0.15

            elif self.sniper_state == self.STATE_LOCKED:
                self.state_timer -= scaled_dt
                self.dir_x = self.locked_dir_x
                self.dir_y = self.locked_dir_y

                if self.state_timer <= 0.0:
                    # 발사 (FIRE!)
                    self.fire()
                    self.sniper_state = self.STATE_COOLDOWN
                    self.state_timer = config.SNIPER_COOLDOWN

    def fire(self) -> None:
        """총구에서 초고속 저격 탄환(SniperBullet) 생성 및 월드 등록"""
        muzzle_dist = self.radius + 8.0
        spawn_x = self.x + self.dir_x * muzzle_dist
        spawn_y = self.y + self.dir_y * muzzle_dist

        bullet = SniperBullet(
            x=spawn_x,
            y=spawn_y,
            dir_x=self.dir_x,
            dir_y=self.dir_y,
        )
        game_world.add_object(bullet, game_world.LAYER_PROJECTILE)

        self.muzzle_flash_timer = 0.12
        game_framework.start_screen_shake(5.0, 0.08)
        sound_manager.play_sfx('sfx_sniper_fire')

    def draw(self) -> None:
        super().draw()

        if self.is_dead or image_manager.get_image('enemy_chaser_sheet') is not None:
            return

        ix = int(self.x)
        iy = int(self.y)

        # 1. 롱 배럴 총신(도형 폴백 시에만 표시) 및 조준선 시작점 산출
        barrel_len = self.radius + 14.0
        bx = int(self.x + self.dir_x * barrel_len)
        by = int(self.y + self.dir_y * barrel_len)
        if image_manager.get_image('enemy_sniper') is None:
            pico2d.draw_line(ix, iy, bx, by, r=220, g=50, b=50)
            pico2d.draw_line(ix, iy + 1, bx, by + 1, r=255, g=80, b=80)

        # 2. 붉은색 조준 레이저(Laser Telegraph) 렌더링
        laser_len = 1800.0
        lx = int(self.x + self.dir_x * laser_len)
        ly = int(self.y + self.dir_y * laser_len)

        if self.sniper_state == self.STATE_AIMING:
            # 충전 진행도(0.0 ~ 1.0)에 따라 선명해지는 점선/실선 레이저
            progress = max(0.0, min(1.0, 1.0 - (self.state_timer / config.SNIPER_AIM_DURATION)))
            alpha_r = int(90 + 165 * progress)
            pico2d.draw_line(bx, by, lx, ly, r=alpha_r, g=30, b=30)

        elif self.sniper_state == self.STATE_LOCKED:
            # 사선 고정 상태: 매우 굵고 밝게 빛나는 위험 경고 레이저 (Bright Crimson Glow)
            pico2d.draw_line(bx, by, lx, ly, r=255, g=30, b=30)
            pico2d.draw_line(bx, by + 1, lx, ly + 1, r=255, g=100, b=100)
            pico2d.draw_line(bx, by - 1, lx, ly - 1, r=255, g=100, b=100)

        # 3. 총구 섬광 (Muzzle Flash)
        if self.muzzle_flash_timer > 0.0:
            pico2d.draw_rectangle(bx - 4, by - 4, bx + 4, by + 4, r=255, g=255, b=120, filled=True)


class Chaser(Enemy):
    """
    근접 추격병 (Chaser) 아키타입 클래스 (PRD 4절, 5주차).
    - 플레이어에게 고속으로 접근하여 근접 발톱 공격을 가하는 기동형 몬스터.
    - 낮은 체력 (50 HP): 정면 수리검 1발(10) + 돌진(40) = 50으로 단 1발 적중 시 즉시 일격 처형 킬각 활성화!
    - 불릿타임 연쇄 돌진(Chain Dash)의 훌륭한 징검다리(Stepping Stone) 역할을 수행함.
    - 근접 거리 도달 시 0.22초간 공격 예비 전조(Windup) 후 15 피해의 근접 할퀴기 공격.
    """
    STATE_CHASE: int    = 0  # 플레이어 고속 추격
    STATE_WINDUP: int   = 1  # 근접 공격 전조 예비 동작 (발톱 발광)
    STATE_STRIKE: int   = 2  # 공격 돌격 및 타격
    STATE_COOLDOWN: int = 3  # 공격 후 쿨다운 대기

    def __init__(
        self,
        x: float,
        y: float,
        dir_x: float = -1.0,
        dir_y: float = 0.0,
        target: Any = None,
        max_hp: float = config.CHASER_MAX_HP,
    ) -> None:
        super().__init__(x=x, y=y, dir_x=dir_x, dir_y=dir_y, target=target, max_hp=max_hp)
        self.radius: float = config.CHASER_RADIUS
        self.move_speed: float = config.CHASER_MOVE_SPEED
        self.turn_rate: float = config.CHASER_TURN_RATE
        self.enemy_type: str = "chaser"

        self.chaser_state: int = self.STATE_CHASE
        self.state_timer: float = 0.0
        self.attack_hit_done: bool = False

        # 장애물 우회 히스테리시스 및 끼임 탈출 상태
        self._nav_obs: Any = None
        self._nav_side: int = 0
        self._prev_x: float = x
        self._prev_y: float = y
        self._expected_move: float = 0.0
        self._was_moving: bool = False
        self._stuck_timer: float = 0.0
        self._unstuck_timer: float = 0.0
        self._unstuck_dir: tuple[float, float] = (0.0, 0.0)

    def _is_point_clear(self, px: float, py: float, margin: float | None = None) -> bool:
        """해당 좌표가 아레나 경계 내부이며 모든 장애물과 겹치지 않는지 검사합니다."""
        pad = (self.radius + 4.0) if margin is None else margin
        if px < pad or px > config.CANVAS_WIDTH - pad:
            return False
        if py < pad or py > config.CANVAS_HEIGHT - pad:
            return False
        for obs in game_world.world[game_world.LAYER_OBSTACLE]:
            if (obs.left - pad) <= px <= (obs.right + pad) and (obs.bottom - pad) <= py <= (obs.top + pad):
                return False
        return True

    def _path_hits_any_obstacle(self, x1: float, y1: float, x2: float, y2: float, pad: float) -> bool:
        """선분 (x1, y1) -> (x2, y2)가 어떤 장애물이라도 스치는지 검사합니다."""
        for obs in game_world.world[game_world.LAYER_OBSTACLE]:
            hit, _ = segment_intersects_aabb(
                x1, y1, x2, y2,
                obs.left - pad, obs.right + pad,
                obs.bottom - pad, obs.top + pad,
            )
            if hit:
                return True
        return False

    def get_navigation_target(self) -> tuple[float, float, Any]:
        """
        장애물 회피를 고려한 내비게이션 목표 지점 (nav_x, nav_y) 및 가로막는 장애물(blocking_obs)을 반환합니다.
        - 플레이어와 직접 사선(Line of Sight) 상에 몸통 반경 기준 장애물이 없는 경우: (player.x, player.y, None)
        - 장애물이 사선을 가로막는 경우: 히스테리시스 및 경계/타 장애물 회피가 적용된 최적 우회 웨이포인트 반환
        """
        if self.target is None or getattr(self.target, 'is_dead', False):
            return self.x, self.y, None

        tx = self.target.x
        ty = self.target.y

        # 1. 플레이어를 향한 직접 사선 검사 (몸통 반경 + 여유 4px로 모서리 걸림 방지)
        blocking_obs = None
        min_t = float('inf')
        los_margin = self.radius + 4.0

        for obs in game_world.world[game_world.LAYER_OBSTACLE]:
            hit, t = segment_intersects_aabb(
                self.x, self.y, tx, ty,
                obs.left - los_margin, obs.right + los_margin,
                obs.bottom - los_margin, obs.top + los_margin
            )
            if hit and 0.0 <= t < min_t:
                min_t = t
                blocking_obs = obs

        # 사선에 장애물이 없다면 플레이어를 직접 타겟으로 반환
        if blocking_obs is None:
            self._nav_obs = None
            self._nav_side = 0
            return tx, ty, None

        # 1-1. 플로우 필드(48x27 BFS)가 구축되어 있다면 다중 방/문을 통과하는 최단 웨이포인트 우선 사용
        wp = pathfinding.get_next_waypoint(self.x, self.y, lookahead=2)
        if wp is not None:
            return wp[0], wp[1], blocking_obs

        # 2. 장애물 모서리 우회 웨이포인트 산출
        obs = blocking_obs
        clearance = self.radius + 24.0

        w_tl = (obs.left - clearance, obs.top + clearance)
        w_tr = (obs.right + clearance, obs.top + clearance)
        w_bl = (obs.left - clearance, obs.bottom - clearance)
        w_br = (obs.right + clearance, obs.bottom - clearance)

        if obs.height >= obs.width:
            if tx < obs.x:
                pos_near, pos_far = w_tr, w_tl
                neg_near, neg_far = w_br, w_bl
            else:
                pos_near, pos_far = w_tl, w_tr
                neg_near, neg_far = w_bl, w_br
        else:
            if ty < obs.y:
                pos_near, pos_far = w_tl, w_bl
                neg_near, neg_far = w_tr, w_br
            else:
                pos_near, pos_far = w_bl, w_tl
                neg_near, neg_far = w_br, w_tr

        def _route_cost(n: tuple[float, float], f: tuple[float, float]) -> float:
            cost = (
                math.hypot(n[0] - self.x, n[1] - self.y)
                + math.hypot(f[0] - n[0], f[1] - n[1])
                + math.hypot(tx - f[0], ty - f[1])
            )
            if not self._is_point_clear(n[0], n[1]):
                cost += 2000.0
            if not self._is_point_clear(f[0], f[1]):
                cost += 2000.0
            return cost

        cost_pos = _route_cost(pos_near, pos_far)
        cost_neg = _route_cost(neg_near, neg_far)

        # 같은 장애물 우회 중에는 120px 이상 확실히 유리할 때만 방향 전환 (좌우/상하 진동 방지)
        if self._nav_obs is obs and self._nav_side != 0:
            if self._nav_side > 0 and cost_neg + 120.0 < cost_pos:
                self._nav_side = -1
            elif self._nav_side < 0 and cost_pos + 120.0 < cost_neg:
                self._nav_side = 1
        else:
            self._nav_obs = obs
            self._nav_side = 1 if cost_pos <= cost_neg else -1

        near, far = (pos_near, pos_far) if self._nav_side > 0 else (neg_near, neg_far)

        # 3. near를 거치지 않고 far로 직행할 수 있는지 모든 장애물 기준으로 검사
        pad = self.radius + 4.0
        if not self._path_hits_any_obstacle(self.x, self.y, far[0], far[1], pad):
            return far[0], far[1], blocking_obs
        return near[0], near[1], blocking_obs

    def _pick_unstuck_dir(self, target_x: float, target_y: float) -> tuple[float, float]:
        """벽·기둥 모서리에 걸렸을 때 열려 있는 접선/대각 탈출 방향을 선택합니다."""
        dx = target_x - self.x
        dy = target_y - self.y
        dist = math.hypot(dx, dy)
        fx, fy = (dx / dist, dy / dist) if dist > 1e-4 else (self.dir_x, self.dir_y)
        candidates = [
            (-fy, fx),
            (fy, -fx),
            (-fy * 0.707 - fx * 0.707, fx * 0.707 - fy * 0.707),
            (fy * 0.707 - fx * 0.707, -fx * 0.707 - fy * 0.707),
        ]
        for cx, cy in candidates:
            if self._is_point_clear(self.x + cx * 48.0, self.y + cy * 48.0, margin=self.radius + 2.0):
                return (cx, cy)
        return (-fy, fx)

    def _move_with_nav(
        self,
        nav_x: float,
        nav_y: float,
        blocking_obs: Any,
        dist_to_player: float,
        stop_dist: float,
        speed: float,
        scaled_dt: float,
    ) -> None:
        """우회 웨이포인트 또는 끼임 탈출 방향으로 이동합니다."""
        if self._unstuck_timer > 0.0:
            self._unstuck_timer = max(0.0, self._unstuck_timer - scaled_dt)
            ux, uy = self._unstuck_dir
            step = speed * scaled_dt
            self.x += ux * step
            self.y += uy * step
            self._was_moving = True
            self._expected_move = step
            return

        nav_dx = nav_x - self.x
        nav_dy = nav_y - self.y
        nav_dist = math.hypot(nav_dx, nav_dy)

        if blocking_obs is not None:
            if nav_dist > 4.0:
                step = speed * scaled_dt
                self.x += (nav_dx / nav_dist) * step
                self.y += (nav_dy / nav_dist) * step
                self._was_moving = True
                self._expected_move = step
        elif dist_to_player > stop_dist:
            step = speed * scaled_dt
            if nav_dist > 1.0:
                self.x += (nav_dx / nav_dist) * step
                self.y += (nav_dy / nav_dist) * step
            else:
                self.x += self.dir_x * step
                self.y += self.dir_y * step
            self._was_moving = True
            self._expected_move = step

    def update(self, scaled_dt: float, unscaled_dt: float) -> None:
        if self.hit_flash_timer > 0.0:
            self.hit_flash_timer = max(0.0, self.hit_flash_timer - unscaled_dt)

        if self.is_dead:
            return

        self._anim_time = getattr(self, '_anim_time', 0.0) + scaled_dt

        if self.target is None or getattr(self.target, 'is_dead', False):
            return

        # 이전 프레임 시작 위치 대비 실제 순변위 검사 (벽/기둥 끼임 감지)
        if self._was_moving and self._expected_move > 0.1 and scaled_dt > 0.0:
            moved = math.hypot(self.x - self._prev_x, self.y - self._prev_y)
            if moved < self._expected_move * 0.25:
                self._stuck_timer += scaled_dt
            else:
                self._stuck_timer = max(0.0, self._stuck_timer - scaled_dt * 2.0)
        self._prev_x = self.x
        self._prev_y = self.y
        self._was_moving = False
        self._expected_move = 0.0

        to_p_x = self.target.x - self.x
        to_p_y = self.target.y - self.y
        dist_to_player = math.hypot(to_p_x, to_p_y)

        # 내비게이션 목표 지점 산출 (직선 사선 or 장애물 모서리 우회 웨이포인트)
        nav_x, nav_y, blocking_obs = self.get_navigation_target()

        if self._stuck_timer >= 0.14 and self._unstuck_timer <= 0.0:
            if self._nav_side != 0:
                self._nav_side = -self._nav_side
            self._unstuck_dir = self._pick_unstuck_dir(nav_x, nav_y)
            self._unstuck_timer = 0.28
            self._stuck_timer = 0.0

        # 시선 회전: 공격 예비/타격 중에는 플레이어 주시, 이동/추격 중에는 내비게이션 목표 주시
        if self.chaser_state in (self.STATE_WINDUP, self.STATE_STRIKE):
            self.update_facing(scaled_dt, self.target.x, self.target.y)
        else:
            self.update_facing(scaled_dt, nav_x, nav_y)

        # 귀속된 수리검 위치 동기화
        for idx, shuriken in enumerate(self.embedded_shurikens):
            ox, oy = self._embedded_offsets[idx]
            shuriken.x = self.x + ox
            shuriken.y = self.y + oy

        target_rad = getattr(self.target, 'radius', 16.0)

        # FSM 상태 전이
        if self.chaser_state == self.STATE_CHASE:
            self._move_with_nav(
                nav_x, nav_y, blocking_obs, dist_to_player,
                self.radius + target_rad, self.move_speed, scaled_dt,
            )

            # 근접 공격 사거리 진입 시 예비 동작(WINDUP) 전이 (장애물이 가로막지 않은 상태여야 함)
            if dist_to_player <= config.CHASER_ATTACK_RANGE and blocking_obs is None:
                self.chaser_state = self.STATE_WINDUP
                self.state_timer = config.CHASER_WINDUP_DURATION

        elif self.chaser_state == self.STATE_WINDUP:
            # 0.22초간 공격 전조 (이동 멈춤, 시선은 플레이어 주시)
            self.state_timer -= scaled_dt
            if self.state_timer <= 0.0:
                self.chaser_state = self.STATE_STRIKE
                self.state_timer = config.CHASER_ATTACK_DURATION
                self.attack_hit_done = False

        elif self.chaser_state == self.STATE_STRIKE:
            # 공격 돌격 (전방으로 짧게 도약)
            lunge_speed = self.move_speed * 1.4
            self.x += self.dir_x * lunge_speed * scaled_dt
            self.y += self.dir_y * lunge_speed * scaled_dt

            # 플레이어 타격 판정 (1회)
            if not self.attack_hit_done:
                hit_range = self.radius + target_rad + 12.0
                if dist_to_player <= hit_range:
                    self.target.take_damage(config.CHASER_ATTACK_DAMAGE)
                    self.attack_hit_done = True

            self.state_timer -= scaled_dt
            if self.state_timer <= 0.0:
                self.chaser_state = self.STATE_COOLDOWN
                self.state_timer = config.CHASER_ATTACK_COOLDOWN

        elif self.chaser_state == self.STATE_COOLDOWN:
            # 공격 후 쿨다운 중에는 느린 속도(35%)로 내비게이션 목표를 향해 접근
            self._move_with_nav(
                nav_x, nav_y, blocking_obs, dist_to_player,
                self.radius + target_rad + 8.0, self.move_speed * 0.35, scaled_dt,
            )

            self.state_timer -= scaled_dt
            if self.state_timer <= 0.0:
                self.chaser_state = self.STATE_CHASE

        # 화면 외곽 경계 클램핑
        self.x = max(self.radius, min(config.CANVAS_WIDTH - self.radius, self.x))
        self.y = max(self.radius, min(config.CANVAS_HEIGHT - self.radius, self.y))

    def draw(self) -> None:
        super().draw()

        if self.is_dead or image_manager.get_image('enemy_chaser_sheet') is not None:
            return

        ix = int(self.x)
        iy = int(self.y)

        # 전방 쐐기형 공격 발톱(Claws / Blades) 시각화
        tx = -self.dir_y
        ty = self.dir_x
        claw_len = self.radius + 8.0
        claw_span = self.radius * 0.75

        # 좌/우 발톱 끝단
        c1_x = int(self.x + self.dir_x * claw_len - tx * claw_span)
        c1_y = int(self.y + self.dir_y * claw_len - ty * claw_span)
        c2_x = int(self.x + self.dir_x * claw_len + tx * claw_span)
        c2_y = int(self.y + self.dir_y * claw_len + ty * claw_span)

        if self.chaser_state == self.STATE_WINDUP:
            # 공격 예비 동작: 날카로운 황금빛 돌격 예고 V자 섬광 (사각형 제거)
            cr, cg, cb = 255, 230, 70
            tip_x = int(self.x + self.dir_x * (claw_len + 8.0))
            tip_y = int(self.y + self.dir_y * (claw_len + 8.0))
            pico2d.draw_line(c1_x, c1_y, tip_x, tip_y, r=cr, g=cg, b=cb)
            pico2d.draw_line(c2_x, c2_y, tip_x, tip_y, r=cr, g=cg, b=cb)
        elif self.chaser_state == self.STATE_STRIKE:
            # 타격 순간: 진홍색 참격 궤적
            tip_x = int(self.x + self.dir_x * (claw_len + 12.0))
            tip_y = int(self.y + self.dir_y * (claw_len + 12.0))
            pico2d.draw_line(c1_x, c1_y, tip_x, tip_y, r=255, g=60, b=60)
            pico2d.draw_line(c2_x, c2_y, tip_x, tip_y, r=255, g=60, b=60)
            pico2d.draw_line(c1_x, c1_y, c2_x, c2_y, r=255, g=140, b=110)
        elif image_manager.get_image('enemy_chaser') is None:
            # 폴백(도형 모드)에서만 정적 주황 발톱 라인 표시
            cr, cg, cb = 240, 120, 30
            pico2d.draw_line(ix, iy, c1_x, c1_y, r=cr, g=cg, b=cb)
            pico2d.draw_line(ix, iy, c2_x, c2_y, r=cr, g=cg, b=cb)

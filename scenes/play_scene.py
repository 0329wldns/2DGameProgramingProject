"""
play_scene.py
메인 전투 스테이지 씬. 플레이어 및 적, 수리검 렌더링과 업데이트가 일어나는 핵심 씬입니다.
"""

from typing import Any
import json
import math
import os
import random
import pico2d
from sdl2 import (
    SDL_QUIT,
    SDL_KEYDOWN,
    SDL_MOUSEMOTION,
    SDL_MOUSEBUTTONDOWN,
    SDL_BUTTON_LEFT,
    SDLK_ESCAPE,
    SDLK_F11,
    SDLK_F1,
    SDLK_RETURN,
    SDLK_SPACE,
    SDLK_UP,
    SDLK_DOWN,
    SDLK_w,
    SDLK_s,
    SDLK_r,
)
import game_framework
import game_world
import sound_manager
import image_manager
import pathfinding
from entities.player import Player, STATE_BULLET_TIME, STATE_DASH
from entities.obstacle import Obstacle
from entities.shuriken import Shuriken
from entities.enemy import Enemy, Shielder, Sniper, SniperBullet, Chaser
from ui.cursor import Cursor
from ui.trajectory import TrajectoryGuide
import config

_STAGES_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'data', 'stages.json')
_ENEMY_CLASSES: dict[str, type[Enemy]] = {
    'Shielder': Shielder,
    'Sniper': Sniper,
    'Chaser': Chaser,
}

_PAUSE_ITEMS: list[str] = ['계속하기', '스테이지 재시작', '타이틀로 돌아가기', '게임 종료']

player: Player | None = None
cursor: Cursor | None = None
trajectory_guide: TrajectoryGuide | None = None
obstacles: list[Obstacle] = []
enemies: list[Enemy] = []
_stages_data: list[dict[str, Any]] = []
current_stage_index: int = 0
stage_state: str = 'PLAYING'
_stage_exit: dict[str, Any] | None = None
_exit_door: Obstacle | None = None
_spawn_points: list[tuple[float, float]] = []
_remaining_waves: list[dict[str, int]] = []
_current_wave: int = 1
_total_waves: int = 1
_pending_wave_spawns: list[tuple[str, float, float]] = []
_wave_telegraph_timer: float = 0.0
_wave_toast_timer: float = 0.0
_clear_toast_timer: float = 0.0
_exiting_timer: float = -1.0
_stage_elapsed: float = 0.0
_total_clear_time: float = 0.0
_fade_in_timer: float = 0.30
_death_overlay_timer: float = 0.0
_is_paused: bool = False
_pause_idx: int = 0
_returning_to_title: float = -1.0
_font_hud: Any = None
_font_banner: Any = None
_font_sub: Any = None
_fonts_loaded: bool = False
_dash_exit_timer: float = 0.0
_dash_exit_theta: float = 0.08
_dash_exit_elapsed: float = 0.0
_dash_exit_dir_sign: float = -1.0
_dash_streak_phase: float = 0.0
_dash_visual_time: float = 0.0
_was_dashing: bool = False
_prev_dash_timer: float = 0.0


def _load_stages_data() -> list[dict[str, Any]]:
    """data/stages.json에서 전체 스테이지 목록을 로드합니다."""
    global _stages_data
    if not _stages_data and os.path.isfile(_STAGES_PATH):
        with open(_STAGES_PATH, 'r', encoding='utf-8') as f:
            payload = json.load(f)
        _stages_data = list(payload.get('stages', []))
    return _stages_data


def _ensure_fonts() -> None:
    """스테이지 HUD 및 배너용 시스템 폰트를 지연 로드합니다."""
    global _font_hud, _font_banner, _font_sub, _fonts_loaded
    if _fonts_loaded:
        return
    _fonts_loaded = True
    font_path = 'C:/Windows/Fonts/malgunbd.ttf'
    if not os.path.isfile(font_path):
        return
    try:
        _font_hud = pico2d.load_font(font_path, 22)
        _font_banner = pico2d.load_font(font_path, 52)
        _font_sub = pico2d.load_font(font_path, 24)
    except Exception:
        _font_hud = _font_banner = _font_sub = None


def init(stage_index: int | None = None) -> None:
    """씬 초기화: 리소스 로드 및 현재 스테이지(stages.json) 엔티티 배치"""
    global player, cursor, trajectory_guide, current_stage_index, stage_state, _stage_exit, _exit_door
    global _spawn_points, _remaining_waves, _current_wave, _total_waves
    global _pending_wave_spawns, _wave_telegraph_timer, _wave_toast_timer
    global _clear_toast_timer, _exiting_timer, _stage_elapsed, _total_clear_time
    global _fade_in_timer, _death_overlay_timer, _is_paused, _pause_idx, _returning_to_title
    global _dash_exit_timer, _dash_visual_time, _was_dashing, _prev_dash_timer

    game_world.clear()
    obstacles.clear()
    enemies.clear()
    game_framework.set_time_scale(1.0)
    sound_manager.init()
    image_manager.init()
    _ensure_fonts()

    stages = _load_stages_data()
    if stage_index is not None:
        current_stage_index = max(0, min(stage_index, max(0, len(stages) - 1)))
    elif stages:
        current_stage_index = max(0, min(current_stage_index, len(stages) - 1))
    else:
        current_stage_index = 0

    if current_stage_index == 0 and stage_index == 0:
        _total_clear_time = 0.0

    stage_cfg = stages[current_stage_index] if stages else {}
    _stage_exit = stage_cfg.get('exit')
    _exit_door = None
    _spawn_points = [(float(pt[0]), float(pt[1])) for pt in stage_cfg.get('spawn_points', [])]
    _remaining_waves = [dict(w) for w in stage_cfg.get('waves', [])]
    _current_wave = 1
    _total_waves = 1 + len(_remaining_waves)
    _pending_wave_spawns = []
    _wave_telegraph_timer = 0.0
    _wave_toast_timer = 0.0
    stage_state = 'PLAYING'
    _clear_toast_timer = 0.0
    _exiting_timer = -1.0
    _stage_elapsed = 0.0
    _fade_in_timer = 0.30
    _death_overlay_timer = 0.0
    _is_paused = False
    _pause_idx = 0
    _returning_to_title = -1.0
    _dash_exit_timer = 0.0
    _dash_visual_time = 0.0
    _was_dashing = False
    _prev_dash_timer = 0.0

    # 시스템 기본 커서를 숨기고 인게임 크로스헤어로 대체
    pico2d.hide_cursor()

    # 인게임 커스텀 조준선 생성 (UI 레이어 등록)
    cursor = Cursor(x=960.0, y=540.0)
    game_world.add_object(cursor, game_world.LAYER_UI)

    # 수리검 투척 및 반사 궤적 가이드 생성
    trajectory_guide = TrajectoryGuide(max_bounces=config.SHURIKEN_MAX_BOUNCE)

    # 플레이어 생성 (stage_cfg['player_spawn'] 기준)
    spawn_pos = stage_cfg.get('player_spawn', [300.0, 540.0])
    player = Player(x=float(spawn_pos[0]), y=float(spawn_pos[1]))
    game_world.add_object(player, game_world.LAYER_PLAYER)

    for p_cfg in stage_cfg.get('pillars', []):
        obs = Obstacle(
            x=float(p_cfg['x']),
            y=float(p_cfg['y']),
            width=float(p_cfg['width']),
            height=float(p_cfg['height']),
            kind=str(p_cfg.get('kind', 'pillar')),
        )
        obstacles.append(obs)
        game_world.add_object(obs, game_world.LAYER_OBSTACLE)

    if _stage_exit is not None:
        side = _stage_exit.get('side', 'right')
        dw, dh = (36.0, 180.0) if side in ('left', 'right') else (180.0, 36.0)
        _exit_door = Obstacle(
            x=float(_stage_exit['x']),
            y=float(_stage_exit['y']),
            width=dw,
            height=dh,
            kind='door',
        )
        obstacles.append(_exit_door)
        game_world.add_object(_exit_door, game_world.LAYER_OBSTACLE)

    pathfinding.build_grid(obstacles)
    pathfinding.update_flow_field(player.x, player.y)

    for e_cfg in stage_cfg.get('enemies', []):
        enemy_cls = _ENEMY_CLASSES.get(e_cfg.get('type', ''), Chaser)
        d = e_cfg.get('dir', [-1.0, 0.0])
        enemy = enemy_cls(
            x=float(e_cfg['x']),
            y=float(e_cfg['y']),
            dir_x=float(d[0]),
            dir_y=float(d[1]),
            target=player,
        )
        enemies.append(enemy)
        game_world.add_object(enemy, game_world.LAYER_ENEMY)


def finish() -> None:
    """씬 종료: 리소스 해제 및 객체 정리"""
    global player, cursor, trajectory_guide, obstacles, enemies
    game_framework.reset_visual_effects()
    pico2d.show_cursor()
    pathfinding.clear()
    game_world.clear()
    obstacles.clear()
    enemies.clear()
    player = None
    cursor = None
    trajectory_guide = None


def restart(stage_index: int | None = None) -> None:
    """현재 스테이지(또는 지정 스테이지)를 초기 상태로 리셋합니다."""
    finish()
    game_framework.set_time_scale(1.0)
    game_framework.reset_visual_effects()
    init(stage_index)


def pause() -> None:
    """씬 일시정지 (서브 씬 푸시 등)"""
    pass


def resume() -> None:
    """씬 재개"""
    pass


def _pause_rect(idx: int) -> tuple[int, int, int, int]:
    """일시정지 메뉴 버튼의 (left, bottom, right, top) 좌표를 반환합니다."""
    cx = config.CANVAS_WIDTH // 2
    top_y = config.CANVAS_HEIGHT // 2 + 55
    btn_w, btn_h, gap = 340, 52, 16
    cy = top_y - idx * (btn_h + gap)
    return (cx - btn_w // 2, cy - btn_h // 2, cx + btn_w // 2, cy + btn_h // 2)


def _toggle_pause() -> None:
    """일시정지 상태를 토글하고 커서 표시를 전환합니다."""
    global _is_paused, _pause_idx
    _is_paused = not _is_paused
    _pause_idx = 0
    if _is_paused:
        pico2d.show_cursor()
    else:
        pico2d.hide_cursor()


def _execute_pause_item(idx: int) -> None:
    """일시정지 메뉴 항목을 실행합니다."""
    global _is_paused, _returning_to_title
    if idx == 0:
        _toggle_pause()
    elif idx == 1:
        _is_paused = False
        restart(current_stage_index)
    elif idx == 2:
        _is_paused = False
        _returning_to_title = 0.22
    elif idx == 3:
        game_framework.quit()


def handle_events() -> None:
    """사용자 입력 이벤트 처리 (ESC 일시정지, F11 전체화면, F1 리셋, 클리어/게임오버 및 플레이어 입력 전달)"""
    global player, cursor, _pause_idx, _returning_to_title
    events = pico2d.get_events()
    for event in events:
        if event.type == SDL_QUIT:
            game_framework.quit()
            continue

        if _returning_to_title >= 0.0:
            continue

        if event.type == SDL_KEYDOWN:
            if event.key == SDLK_F11:
                game_framework.toggle_fullscreen()
                continue
            elif event.key == SDLK_F1:
                restart(current_stage_index)
                continue
            elif event.key == SDLK_ESCAPE:
                if stage_state in ('GAME_OVER', 'ALL_CLEAR'):
                    _returning_to_title = 0.22
                elif stage_state in ('PLAYING', 'EXIT_OPEN'):
                    _toggle_pause()
                continue

            if _is_paused:
                if event.key in (SDLK_UP, SDLK_w):
                    _pause_idx = (_pause_idx - 1) % len(_PAUSE_ITEMS)
                elif event.key in (SDLK_DOWN, SDLK_s):
                    _pause_idx = (_pause_idx + 1) % len(_PAUSE_ITEMS)
                elif event.key in (SDLK_SPACE, SDLK_RETURN):
                    _execute_pause_item(_pause_idx)
                    return
                continue

            if stage_state == 'GAME_OVER' and event.key in (SDLK_SPACE, SDLK_RETURN, SDLK_r):
                restart(current_stage_index)
                continue
            elif stage_state == 'ALL_CLEAR' and event.key in (SDLK_SPACE, SDLK_RETURN, SDLK_r):
                restart(0)
                continue

        if _is_paused:
            if event.type == SDL_MOUSEMOTION:
                mx = float(event.x)
                my = float(config.CANVAS_HEIGHT - 1 - event.y)
                for idx in range(len(_PAUSE_ITEMS)):
                    l, b, r, t = _pause_rect(idx)
                    if l <= mx <= r and b <= my <= t:
                        _pause_idx = idx
                        break
            elif event.type == SDL_MOUSEBUTTONDOWN and event.button == SDL_BUTTON_LEFT:
                mx = float(event.x)
                my = float(config.CANVAS_HEIGHT - 1 - event.y)
                for idx in range(len(_PAUSE_ITEMS)):
                    l, b, r, t = _pause_rect(idx)
                    if l <= mx <= r and b <= my <= t:
                        _execute_pause_item(idx)
                        return
            continue

        # 커서 위치 갱신
        if cursor:
            cursor.handle_event(event)

        # 게임 오버/올 클리어 상태에서는 전투 입력 차단
        if stage_state in ('GAME_OVER', 'ALL_CLEAR'):
            continue

        # 시스템 단에서 가로채지 않은 모든 이벤트(WASD, SPACE, 마우스 등)는 플레이어에게 전달
        if player:
            player.handle_event(event)


def _is_spawn_clear(px: float, py: float, margin: float = 30.0) -> bool:
    """스폰 후보 좌표가 벽/기둥과 겹치지 않는지 검사합니다."""
    for obs in obstacles:
        if (obs.left - margin) <= px <= (obs.right + margin) and (obs.bottom - margin) <= py <= (obs.top + margin):
            return False
    return True


def _pick_smart_spawn_points(wave_counts: dict[str, int]) -> list[tuple[str, float, float]]:
    """플레이어 현재 위치를 기준으로 적 타입별 최적 거리대의 랜덤 스폰 좌표를 선정합니다."""
    px = player.x if player is not None else 960.0
    py = player.y if player is not None else 540.0

    pool = [pt for pt in _spawn_points if _is_spawn_clear(pt[0], pt[1])]
    if not pool:
        pool = [(960.0, 540.0)]

    chosen: list[tuple[str, float, float]] = []
    used: list[tuple[float, float]] = []
    ideal_dist = {'Sniper': 820.0, 'Shielder': 520.0, 'Chaser': 420.0}

    for etype in ('Sniper', 'Shielder', 'Chaser'):
        count = int(wave_counts.get(etype, 0))
        target_d = ideal_dist[etype]
        for _ in range(count):
            candidates = [
                pt for pt in pool
                if all(math.hypot(pt[0] - ux, pt[1] - uy) >= 85.0 for ux, uy in used)
            ]
            if not candidates:
                candidates = pool

            def _score(pt: tuple[float, float]) -> float:
                d = math.hypot(pt[0] - px, pt[1] - py)
                too_close = 5000.0 if d < 240.0 else 0.0
                return abs(d - target_d) + too_close

            candidates.sort(key=_score)
            pick = random.choice(candidates[:min(3, len(candidates))])
            used.append(pick)
            chosen.append((etype, pick[0], pick[1]))
    return chosen


def _spawn_wave_enemies(spawns: list[tuple[str, float, float]]) -> None:
    """예고된 웨이브 적들을 월드에 생성하고 플레이어 방향을 바라보게 배치합니다."""
    px = player.x if player is not None else 960.0
    py = player.y if player is not None else 540.0
    for etype, sx, sy in spawns:
        dx, dy = px - sx, py - sy
        dlen = math.hypot(dx, dy)
        dir_x, dir_y = (dx / dlen, dy / dlen) if dlen > 1e-4 else (-1.0, 0.0)
        enemy_cls = _ENEMY_CLASSES.get(etype, Chaser)
        enemy = enemy_cls(x=sx, y=sy, dir_x=dir_x, dir_y=dir_y, target=player)
        enemies.append(enemy)
        game_world.add_object(enemy, game_world.LAYER_ENEMY)


def update(scaled_dt: float, unscaled_dt: float) -> None:
    """월드 엔티티 상태 갱신, 충돌 처리 및 스테이지/웨이브 진행 상태 판정"""
    global _dash_exit_timer, _dash_exit_theta, _dash_exit_elapsed, _dash_exit_dir_sign
    global _dash_streak_phase, _dash_visual_time, _was_dashing, _prev_dash_timer
    global stage_state, _clear_toast_timer, _exiting_timer, _stage_elapsed, _total_clear_time
    global _fade_in_timer, _death_overlay_timer, _returning_to_title
    global _wave_telegraph_timer, _wave_toast_timer, _pending_wave_spawns, _current_wave

    if _returning_to_title >= 0.0:
        _returning_to_title -= unscaled_dt
        if _returning_to_title <= 0.0:
            from scenes import title_scene
            game_framework.change_scene(title_scene)
        return

    if _fade_in_timer > 0.0:
        _fade_in_timer = max(0.0, _fade_in_timer - unscaled_dt)

    if _is_paused:
        return

    if stage_state == 'PLAYING':
        _stage_elapsed += unscaled_dt
        if player is not None:
            pathfinding.update_flow_field(player.x, player.y)
        if _wave_toast_timer > 0.0:
            _wave_toast_timer = max(0.0, _wave_toast_timer - unscaled_dt)
        if _wave_telegraph_timer > 0.0:
            _wave_telegraph_timer -= unscaled_dt
            if _wave_telegraph_timer <= 0.0 and _pending_wave_spawns:
                _spawn_wave_enemies(_pending_wave_spawns)
                _pending_wave_spawns.clear()
    elif stage_state == 'EXIT_OPEN':
        _clear_toast_timer = max(0.0, _clear_toast_timer - unscaled_dt)
        if player is not None and _stage_exit is not None:
            ex = float(_stage_exit['x'])
            ey = float(_stage_exit['y'])
            if math.hypot(player.x - ex, player.y - ey) <= 64.0:
                stage_state = 'EXITING'
                _exiting_timer = 0.28
    elif stage_state == 'EXITING':
        _exiting_timer -= unscaled_dt
        if _exiting_timer <= 0.0:
            restart(current_stage_index + 1)
        return
    elif stage_state == 'GAME_OVER':
        _death_overlay_timer = min(0.35, _death_overlay_timer + unscaled_dt)
    if player is not None and player.state == STATE_DASH:
        # 새 돌진 진입 또는 연쇄 재돌진(dash_timer 리셋)마다 가속 연출 타이머를 확실히 초기화
        if (not _was_dashing) or (player.dash_timer > _prev_dash_timer + 1e-5):
            _dash_visual_time = 0.0
        _was_dashing = True
        _prev_dash_timer = player.dash_timer
        _dash_exit_timer = 0.12
        _dash_exit_theta = _compute_cinematic_slant(player.dash_dir_x, player.dash_dir_y)
        _dash_exit_elapsed = max(0.0, player.dash_duration - player.dash_timer)
        _dash_exit_dir_sign = -1.0 if player.dash_dir_x >= 0.0 else 1.0
        _dash_visual_time += unscaled_dt
        # 초반 쾌속(2600 px/s) -> 0.55초에 걸쳐 완만하게 최소 속도(240 px/s)까지 감속
        if _dash_visual_time < 0.55:
            t_v = _dash_visual_time / 0.55
            vis_speed = 2600.0 + (700.0 - 2600.0) * (t_v ** 1.2)
        else:
            vis_speed = 700.0
        _dash_streak_phase += unscaled_dt * vis_speed
    elif _dash_exit_timer > 0.0:
        _was_dashing = False
        _prev_dash_timer = 0.0
        _dash_exit_timer = max(0.0, _dash_exit_timer - unscaled_dt)
        _dash_exit_elapsed += unscaled_dt * 0.25
        _dash_streak_phase += unscaled_dt * 900.0
    else:
        _was_dashing = False
        _prev_dash_timer = 0.0
        _dash_visual_time = 0.0

    # 1. 모든 엔티티 위치 및 상태 갱신
    game_world.update(scaled_dt, unscaled_dt)
    if player is not None and player.state == STATE_DASH:
        _prev_dash_timer = player.dash_timer

    # 2. 적 호버(Hover) 검사 (스마트 에임 어시스트 타겟과 1:1 동기화)
    for enemy in enemies:
        enemy.is_hovered = False

    if player:
        best_target = player.find_aim_assist_target(allow_all_alive=False)
        if best_target is not None:
            best_target.is_hovered = True

    # 2. 플레이어 및 적 vs 장애물 충돌 보정 (Sliding)
    for obs in obstacles:
        if player:
            obs.resolve_player_collision(player)
        for enemy in enemies:
            if not enemy.is_dead:
                obs.resolve_entity_collision(enemy)

    # 2.5. 엔티티 상호 충돌 및 겹침 방지 (Circle-Circle Separation)
    # (1) 적 vs 적 상호 밀어내기
    enemy_count = len(enemies)
    for i in range(enemy_count):
        e1 = enemies[i]
        if getattr(e1, 'is_dead', False) or getattr(e1, 'hp', 0.0) <= 0.0:
            continue
        for j in range(i + 1, enemy_count):
            e2 = enemies[j]
            if getattr(e2, 'is_dead', False) or getattr(e2, 'hp', 0.0) <= 0.0:
                continue
            dx = e2.x - e1.x
            dy = e2.y - e1.y
            dist = math.hypot(dx, dy)
            min_dist = e1.radius + e2.radius
            if dist < min_dist:
                if dist > 0.001:
                    overlap = (min_dist - dist) * 0.5
                    nx = dx / dist
                    ny = dy / dist
                    e1.x -= nx * overlap
                    e1.y -= ny * overlap
                    e2.x += nx * overlap
                    e2.y += ny * overlap
                else:
                    e1.x -= 1.0
                    e2.x += 1.0

    # (2) 플레이어 vs 적 상호 밀어내기 (일섬 관통 돌진 STATE_DASH 중에는 관통이므로 제외)
    if player and getattr(player, 'state', None) != STATE_DASH:
        for enemy in enemies:
            if getattr(enemy, 'is_dead', False) or getattr(enemy, 'hp', 0.0) <= 0.0:
                continue
            dx = enemy.x - player.x
            dy = enemy.y - player.y
            dist = math.hypot(dx, dy)
            min_dist = player.radius + enemy.radius
            if dist < min_dist:
                if dist > 0.001:
                    overlap = min_dist - dist
                    nx = dx / dist
                    ny = dy / dist
                    player.x -= nx * overlap * 0.5
                    player.y -= ny * overlap * 0.5
                    enemy.x += nx * overlap * 0.5
                    enemy.y += ny * overlap * 0.5
                else:
                    player.x -= 1.0
                    enemy.x += 1.0

    # 3. 투사체(수리검 및 저격 탄환) vs 장애물/플레이어/적 충돌 판정
    projectiles = game_world.world[game_world.LAYER_PROJECTILE]
    for obj in list(projectiles):
        if isinstance(obj, Shuriken):
            for obs in obstacles:
                obs.resolve_shuriken_collision(obj)
            for enemy in enemies:
                if enemy.resolve_shuriken_collision(obj):
                    break
        elif isinstance(obj, SniperBullet):
            # 저격 탄환 vs 장애물(기둥) 충돌 시 소멸
            hit_obs = False
            for obs in obstacles:
                closest_x = max(obs.left, min(obj.x, obs.right))
                closest_y = max(obs.bottom, min(obj.y, obs.top))
                if math.hypot(obj.x - closest_x, obj.y - closest_y) < obj.radius:
                    obj.destroy()
                    hit_obs = True
                    break
            if hit_obs:
                continue

            # 저격 탄환 vs 플레이어 피격 충돌 (주의: 구르기 무적 없음! 닿으면 무조건 데미지)
            if player:
                p_dist = math.hypot(obj.x - player.x, obj.y - player.y)
                if p_dist < obj.radius + player.radius:
                    player.take_damage(obj.damage)
                    obj.destroy()

    # 4. 웨이브 전환, 스테이지 클리어 및 게임 오버 판정
    if stage_state == 'PLAYING':
        if player is not None and player.hp <= 0.0:
            stage_state = 'GAME_OVER'
            _death_overlay_timer = 0.0
            _pending_wave_spawns.clear()
            _wave_telegraph_timer = 0.0
            game_framework.set_time_scale(1.0)
        elif not _pending_wave_spawns and enemies and all(getattr(e, 'is_dead', False) or getattr(e, 'hp', 0.0) <= 0.0 for e in enemies):
            if _remaining_waves:
                next_wave = _remaining_waves.pop(0)
                _current_wave += 1
                _pending_wave_spawns = _pick_smart_spawn_points(next_wave)
                _wave_telegraph_timer = 1.0
                _wave_toast_timer = 1.4
            else:
                game_framework.set_time_scale(1.0)
                _total_clear_time += _stage_elapsed
                stages = _load_stages_data()
                if _stage_exit is not None and current_stage_index + 1 < len(stages):
                    stage_state = 'EXIT_OPEN'
                    _clear_toast_timer = 2.2
                    if _exit_door is not None:
                        if _exit_door in obstacles:
                            obstacles.remove(_exit_door)
                        game_world.remove_object(_exit_door)
                else:
                    stage_state = 'ALL_CLEAR'


def _draw_player_hud(p: Player) -> None:
    """좌상단 세피리아풍 픽셀 체력바 + 혼령 쿠나이 탄창 HUD"""
    hud_x = 152
    hud_y = config.CANVAS_HEIGHT - 36
    hp_frame = image_manager.get_image('hud_hp_frame')
    hp_fill = image_manager.get_image('hud_hp_fill')
    kunai_on = image_manager.get_image('hud_kunai_on')
    kunai_off = image_manager.get_image('hud_kunai_off')

    hp_ratio = max(0.0, min(1.0, p.hp / max(1e-5, p.max_hp)))
    if hp_frame is not None:
        hp_frame.draw(hud_x, hud_y, 240, 30)
        if hp_fill is not None and hp_ratio > 0.0:
            fill_w = max(1, int(round(hp_fill.w * hp_ratio)))
            fill_left = hud_x - 120 + 30
            hp_fill.clip_draw_to_origin(0, 0, fill_w, hp_fill.h, fill_left, hud_y - 6)

    if kunai_on is not None and kunai_off is not None:
        start_kx = 70
        ky = hud_y - 32
        for i in range(p.max_ammo):
            icon = kunai_on if i < p.current_ammo else kunai_off
            icon.draw(start_kx + i * 24, ky, 16, 26)


def _compute_cinematic_slant(dx: float, dy: float) -> float:
    """대시 방향에 맞춰 화면 양 끝까지 끊기지 않는 사선 기울기(±2.5°~±3.7°) 계산"""
    if math.hypot(dx, dy) < 1e-4:
        return 0.045
    fx = abs(dx)
    fy = -dy if dx < 0.0 else dy
    angle = math.atan2(fy, max(1e-4, fx))
    # 1920px 가로폭 기준 양 끝이 화면 밖으로 끊기지 않도록 config.CINEMATIC_MAX_SLANT_RAD 이내로 유지
    max_slant = config.CINEMATIC_MAX_SLANT_RAD
    angle = max(-max_slant, min(max_slant, angle * 0.14))
    if abs(angle) < 0.04:
        angle = 0.04 if fy >= 0.0 else -0.04
    return angle


def _draw_cinematic_overlay(p: Player) -> None:
    """불릿타임 & 일섬 돌진 시 시야를 가리지 않는 반투명 사선 레터박스 + 스피드 라인 연출"""
    is_dash = (p.state == STATE_DASH)
    is_bt = (p.state == STATE_BULLET_TIME)
    is_dash_exit = (not is_dash and not is_bt and _dash_exit_timer > 0.0)
    if not (is_dash or is_bt or is_dash_exit):
        return

    if is_dash or is_dash_exit:
        dur = max(1e-5, p.dash_duration)
        if is_dash_exit:
            exit_prog = 1.0 - max(0.0, min(1.0, _dash_exit_timer / 0.12))
            elapsed = _dash_exit_elapsed
            intensity = max(0.0, 1.0 - exit_prog) * 0.65
            theta = _dash_exit_theta
            streak_speed = 16000.0
            dir_sign = _dash_exit_dir_sign
            min_inset = 960.0 * math.tan(abs(theta)) + 8.0
            start_inset = max(min_inset, config.CINEMATIC_DASH_INSET) * 0.25
            # 사선 바와 함께 위/아래 화면 밖(-130px)으로 밀려나며 퇴장
            inset = start_inset - (start_inset + 130.0) * exit_prog
        else:
            elapsed = max(0.0, dur - p.dash_timer)
            prog = min(1.0, elapsed / dur)
            # 초반 1프레임부터 즉시 최대 전개되어 가속 연출이 묻히지 않도록 함
            snap = min(1.0, max(0.45, prog * 30.0))
            fade_out = 1.0 if p.dash_timer > dur * 0.2 else max(0.25, p.dash_timer / (dur * 0.2))
            intensity = snap * fade_out
            theta = _compute_cinematic_slant(p.dash_dir_x, p.dash_dir_y)
            # 돌진 급발진 커브(PLAYER_DASH_BURST_START -> END)와 동일한 적분 거리로 스피드라인 속도 연동
            avg_burst = config.PLAYER_DASH_BURST_START + 0.5 * (config.PLAYER_DASH_BURST_END - config.PLAYER_DASH_BURST_START) * prog
            streak_speed = 48000.0 * avg_burst
            dir_sign = -1.0 if p.dash_dir_x >= 0.0 else 1.0
            min_inset = 960.0 * math.tan(abs(theta)) + 8.0
            inset = max(min_inset, config.CINEMATIC_DASH_INSET) * intensity
        bar_alpha = config.CINEMATIC_DASH_BAR_ALPHA * intensity
        v_alpha = 0.68 * intensity
        streak_count = config.CINEMATIC_SPEEDLINE_COUNT
    else:
        if p.bullet_time_duration <= 0.0:
            return
        ratio = max(0.0, min(1.0, p.bullet_time_timer / p.bullet_time_duration))
        elapsed = max(0.0, p.bullet_time_duration - p.bullet_time_timer)
        enter_t = min(1.0, elapsed / 0.12)
        enter_ease = 1.0 - (1.0 - enter_t) * (1.0 - enter_t)
        exit_scale = 1.0 if ratio > 0.25 else (0.18 + 0.82 * (ratio / 0.25))
        intensity = enter_ease * exit_scale
        # 불릿타임 중에는 마우스 움직임에 따라 프레임이 흔들리지 않도록 고정 사선각 유지
        theta = 0.042
        inset = 46.0 * intensity
        bar_alpha = 0.42 * intensity
        v_alpha = (0.82 * enter_ease) if ratio > 0.25 else (0.50 + 0.30 * abs(math.sin(p.bullet_time_timer * 18.0))) * exit_scale
        streak_count = 8
        streak_speed = 650.0
        dir_sign = 1.0

    # 1. 극적인 심해·청록 비네팅 (산데비스탄 돌진 & 불릿타임 심리스 연결)
    vignette = image_manager.get_image('bullet_time_vignette')
    if vignette is not None:
        vignette.opacify(max(0.0, min(1.0, v_alpha)))
        vignette.draw(config.CANVAS_WIDTH // 2, config.CANVAS_HEIGHT // 2, config.CANVAS_WIDTH, config.CANVAS_HEIGHT)
        vignette.opacify(1.0)

    # 2. 사선 각도를 따라 화면 상·하단 경계를 스치는 스피드 라인 (퇴장 시 사선 바와 함께 위/아래로 밀려남)
    ux, uy = math.cos(theta), math.sin(theta)
    nx, ny = -uy, ux
    cx = config.CANVAS_WIDTH * 0.5
    H = float(config.CANVAS_HEIGHT)
    for i in range(streak_count):
        side = 1.0 if (i % 2 == 0) else -1.0
        band_offset = 10.0 + ((i * 19) % 72)
        line_len = (190.0 + ((i * 61) % 260)) if (is_dash or is_dash_exit) else (90.0 + ((i * 53) % 130))
        base_phase = _dash_streak_phase if (is_dash or is_dash_exit) else (elapsed * streak_speed)
        travel = (((base_phase * dir_sign + i * 173.0) % 2600.0) - 1300.0)
        base_y = (H - inset - band_offset) if side > 0 else (inset + band_offset)
        sx = cx + ux * travel
        sy = base_y + uy * travel
        ex = sx + ux * line_len
        ey = sy + uy * line_len
        if (is_dash or is_dash_exit) and i % 3 == 0:
            lr, lg, lb = 230, 255, 255
        else:
            lr, lg, lb = 40, 225, 255
        pico2d.draw_line(int(sx), int(sy), int(ex), int(ey), r=lr, g=lg, b=lb)
        if is_dash or is_dash_exit:
            pico2d.draw_line(int(sx + nx), int(sy + ny), int(ex + nx), int(ey + ny), r=lr, g=lg, b=lb)

    # 3. 반투명 사선 검은 시네마틱 프레임 (상단/하단 회전 바 + 청록 림라인)
    cinema_bar = image_manager.get_image('cinema_bar')
    if cinema_bar is not None and inset > 1.0:
        bar_w, bar_h = 2800, 320
        half_h = bar_h * 0.5
        cinema_bar.opacify(max(0.0, min(1.0, bar_alpha)))
        top_cx = cx - math.sin(theta) * half_h
        top_cy = (H - inset) + math.cos(theta) * half_h
        cinema_bar.composite_draw(theta, '', int(top_cx), int(top_cy), bar_w, bar_h)

        bot_cx = cx + math.sin(theta) * half_h
        bot_cy = inset - math.cos(theta) * half_h
        cinema_bar.composite_draw(theta, 'v', int(bot_cx), int(bot_cy), bar_w, bar_h)
        cinema_bar.opacify(1.0)

    # 4. 불릿타임 중 느리게 부유하는 청록 영혼 불티
    if is_bt:
        for idx in range(12):
            seed_x = ((idx * 317 + 131) % 1760) + 80
            seed_y = ((idx * 193 + 97) % 820) + 130
            drift_x = math.sin(elapsed * 1.4 + idx * 1.7) * 14.0
            drift_y = elapsed * (10.0 + (idx % 3) * 5.0)
            mx = int(seed_x + drift_x)
            my = int((seed_y + drift_y - 120) % 840 + 120)
            pico2d.draw_rectangle(mx - 1, my - 1, mx + 1, my + 1, r=120, g=245, b=255, filled=True)


def _shift_world_objects(dx: int, dy: int) -> None:
    """카메라 킥·진동 시 SDL 뷰포트 이동 없이 월드 객체만 임시 오프셋 이동"""
    if dx == 0 and dy == 0:
        return
    for layer in game_world.world:
        for obj in layer:
            if hasattr(obj, 'x') and hasattr(obj, 'y'):
                obj.x += dx
                obj.y += dy
            if hasattr(obj, 'afterimages'):
                for img in obj.afterimages:
                    img[0] += dx
                    img[1] += dy


def _draw_pause_menu() -> None:
    """ESC 일시정지 오버레이 및 인터랙티브 메뉴 렌더링"""
    cx = config.CANVAS_WIDTH // 2
    cy = config.CANVAS_HEIGHT // 2
    bar = image_manager.get_image('cinema_bar')
    if bar is not None:
        bar.opacify(0.68)
        bar.draw(cx, cy, config.CANVAS_WIDTH, config.CANVAS_HEIGHT)
        bar.opacify(1.0)

    pico2d.draw_rectangle(cx - 230, cy - 205, cx + 230, cy + 195, r=12, g=16, b=26, filled=True)
    pico2d.draw_rectangle(cx - 230, cy - 205, cx + 230, cy + 195, r=0, g=230, b=255, filled=False)
    if _font_banner is not None:
        _font_banner.draw(cx - 108, cy + 140, 'PAUSED', (140, 248, 255))

    for idx, label in enumerate(_PAUSE_ITEMS):
        l, b, r, t = _pause_rect(idx)
        if idx == _pause_idx:
            pico2d.draw_rectangle(l, b, r, t, r=20, g=40, b=60, filled=True)
            pico2d.draw_rectangle(l, b, r, t, r=0, g=235, b=255, filled=False)
            pico2d.draw_rectangle(l, b, l + 6, t, r=120, g=250, b=255, filled=True)
            color = (225, 255, 255)
            text = f'▶  {label}'
        else:
            pico2d.draw_rectangle(l, b, r, t, r=16, g=20, b=32, filled=True)
            pico2d.draw_rectangle(l, b, r, t, r=50, g=75, b=95, filled=False)
            color = (165, 185, 200)
            text = f'    {label}'
        if _font_sub is not None:
            _font_sub.draw(l + 32, (b + t) // 2, text, color)


def _draw_exit_gate(ox: int = 0, oy: int = 0) -> None:
    """출구 개방 시 열린 문틀(미닫이 문짝) 및 GO 화살표 렌더링 (봉인 중에는 _exit_door가 물리 문짝 담당)"""
    if _stage_exit is None or stage_state not in ('EXIT_OPEN', 'EXITING'):
        return
    ex = int(_stage_exit['x']) + ox
    ey = int(_stage_exit['y']) + oy
    side = _stage_exit.get('side', 'right')

    # 열린 문틀(목재 문지방 + 양옆으로 젖혀진 미닫이 문짝)
    if side in ('right', 'left'):
        pico2d.draw_rectangle(ex - 16, ey - 88, ex + 16, ey + 88, r=36, g=28, b=34, filled=True)
        pico2d.draw_rectangle(ex - 16, ey - 88, ex + 16, ey + 88, r=90, g=235, b=245, filled=False)
        # 양옆으로 열린 문짝
        pico2d.draw_rectangle(ex - 14, ey + 70, ex + 14, ey + 92, r=78, g=50, b=42, filled=True)
        pico2d.draw_rectangle(ex - 14, ey - 92, ex + 14, ey - 70, r=78, g=50, b=42, filled=True)
    else:
        pico2d.draw_rectangle(ex - 88, ey - 16, ex + 88, ey + 16, r=36, g=28, b=34, filled=True)
        pico2d.draw_rectangle(ex - 88, ey - 16, ex + 88, ey + 16, r=90, g=235, b=245, filled=False)
        pico2d.draw_rectangle(ex - 92, ey - 14, ex - 70, ey + 14, r=78, g=50, b=42, filled=True)
        pico2d.draw_rectangle(ex + 70, ey - 14, ex + 92, ey + 14, r=78, g=50, b=42, filled=True)

    # 출구 방향 안내 화살표 (GO ->)
    arrow_off = int(math.sin(_stage_elapsed * 7.0) * 10.0)
    if side == 'right':
        ax, ay = ex - 68 + arrow_off, ey
        pico2d.draw_line(ax - 18, ay, ax + 14, ay, r=120, g=255, b=255)
        pico2d.draw_line(ax + 2, ay + 12, ax + 14, ay, r=120, g=255, b=255)
        pico2d.draw_line(ax + 2, ay - 12, ax + 14, ay, r=120, g=255, b=255)
        if _font_hud is not None:
            _font_hud.draw(ax - 54, ay + 28, 'GO ->', (140, 255, 255))
    elif side == 'top':
        ax, ay = ex, ey - 68 + arrow_off
        pico2d.draw_line(ax, ay - 18, ax, ay + 14, r=120, g=255, b=255)
        pico2d.draw_line(ax - 12, ay + 2, ax, ay + 14, r=120, g=255, b=255)
        pico2d.draw_line(ax + 12, ay + 2, ax, ay + 14, r=120, g=255, b=255)
        if _font_hud is not None:
            _font_hud.draw(ax - 22, ay - 36, 'GO', (140, 255, 255))


def _draw_wave_telegraphs(ox: int = 0, oy: int = 0) -> None:
    """다음 웨이브 스폰 지점에 1.0초간 바닥 소환 예고 마커를 렌더링합니다."""
    if not _pending_wave_spawns or _wave_telegraph_timer <= 0.0:
        return
    prog = 1.0 - max(0.0, min(1.0, _wave_telegraph_timer / 1.0))
    outer_r = int(34 - 10 * prog)
    inner_r = max(4, int(22 * (1.0 - prog)))
    color_map = {
        'Sniper': (255, 65, 90),
        'Shielder': (70, 225, 255),
        'Chaser': (255, 180, 60),
    }
    for etype, sx, sy in _pending_wave_spawns:
        cx = int(sx) + ox
        cy = int(sy) + oy
        r, g, b = color_map.get(etype, (255, 100, 120))
        for rad in (outer_r, inner_r):
            pico2d.draw_line(cx, cy + rad, cx + rad, cy, r=r, g=g, b=b)
            pico2d.draw_line(cx + rad, cy, cx, cy - rad, r=r, g=g, b=b)
            pico2d.draw_line(cx, cy - rad, cx - rad, cy, r=r, g=g, b=b)
            pico2d.draw_line(cx - rad, cy, cx, cy + rad, r=r, g=g, b=b)


def _draw_stage_ui() -> None:
    """상단 중앙 스테이지 진행도 및 클리어/게임오버 배너 렌더링"""
    stages = _load_stages_data()
    total = max(1, len(stages))
    stage_num = current_stage_index + 1
    alive_count = sum(1 for e in enemies if not getattr(e, 'is_dead', False) and getattr(e, 'hp', 0.0) > 0.0)

    cx = config.CANVAS_WIDTH // 2
    cy = config.CANVAS_HEIGHT // 2
    top_y = config.CANVAS_HEIGHT - 34

    # 상단 중앙 스테이지 정보 바 (스테이지 + 웨이브 + 남은 적 + 경과 시간)
    bar_w = 275 if _total_waves > 1 else 235
    pico2d.draw_rectangle(cx - bar_w, top_y - 18, cx + bar_w, top_y + 18, r=14, g=16, b=26, filled=True)
    pico2d.draw_rectangle(cx - bar_w, top_y - 18, cx + bar_w, top_y + 18, r=0, g=220, b=245, filled=False)
    if _font_hud is not None:
        status_txt = '출구 개방!' if stage_state == 'EXIT_OPEN' else f'적 {alive_count}'
        wave_txt = f'   |   WAVE {_current_wave}/{_total_waves}' if _total_waves > 1 else ''
        _font_hud.draw(
            cx - bar_w + 24, top_y,
            f'STAGE {stage_num}/{total}{wave_txt}   |   {status_txt}   |   {_stage_elapsed:.1f}s',
            (120, 255, 255) if stage_state == 'EXIT_OPEN' else (225, 250, 255),
        )

    if stage_state == 'PLAYING' and _wave_toast_timer > 0.0:
        pico2d.draw_rectangle(cx - 210, top_y - 72, cx + 210, top_y - 28, r=24, g=14, b=22, filled=True)
        pico2d.draw_rectangle(cx - 210, top_y - 72, cx + 210, top_y - 28, r=255, g=110, b=90, filled=False)
        if _font_sub is not None:
            _font_sub.draw(cx - 170, top_y - 50, f'WAVE {_current_wave} / {_total_waves}  ·  증원 출현!', (255, 190, 160))

    if stage_state == 'EXIT_OPEN' and _clear_toast_timer > 0.0:
        pico2d.draw_rectangle(cx - 280, top_y - 72, cx + 280, top_y - 28, r=10, g=20, b=30, filled=True)
        pico2d.draw_rectangle(cx - 280, top_y - 72, cx + 280, top_y - 28, r=0, g=235, b=255, filled=False)
        if _font_sub is not None:
            _font_sub.draw(cx - 245, top_y - 50, f'STAGE CLEAR! ({_stage_elapsed:.2f}s)  ·  출구로 이동하세요', (140, 252, 255))
    elif stage_state == 'GAME_OVER':
        ink = image_manager.get_image('death_ink')
        fade_k = max(0.0, min(1.0, _death_overlay_timer / 0.35))
        if ink is not None and player is not None:
            ink.opacify(0.75 * fade_k)
            ink.draw(int(player.x), int(player.y), 220, 220)
            ink.opacify(1.0)
        if _death_overlay_timer >= 0.15:
            bar = image_manager.get_image('cinema_bar')
            if bar is not None:
                bar.opacify(0.72 * fade_k)
                bar.draw(cx, cy, config.CANVAS_WIDTH, 220)
                bar.opacify(1.0)
            pico2d.draw_line(0, cy + 110, config.CANVAS_WIDTH, cy + 110, r=245, g=65, b=85)
            pico2d.draw_line(0, cy - 110, config.CANVAS_WIDTH, cy - 110, r=245, g=65, b=85)
            if _font_banner is not None:
                _font_banner.draw(cx - 170, cy + 28, 'GAME OVER', (255, 90, 110))
            if _font_sub is not None:
                _font_sub.draw(cx - 255, cy - 44, 'SPACE / R / F1 : 재도전   |   ESC : 타이틀로', (245, 225, 230))
    elif stage_state == 'ALL_CLEAR':
        bar = image_manager.get_image('cinema_bar')
        if bar is not None:
            bar.opacify(0.76)
            bar.draw(cx, cy, config.CANVAS_WIDTH, 240)
            bar.opacify(1.0)
        pico2d.draw_line(0, cy + 120, config.CANVAS_WIDTH, cy + 120, r=80, g=255, b=230)
        pico2d.draw_line(0, cy - 120, config.CANVAS_WIDTH, cy - 120, r=80, g=255, b=230)
        if _font_banner is not None:
            _font_banner.draw(cx - 175, cy + 36, 'ALL CLEAR!', (120, 255, 235))
        if _font_sub is not None:
            _font_sub.draw(
                cx - 310, cy - 42,
                f'총 클리어 타임 {_total_clear_time:.2f}s   |   SPACE / R : 처음부터   |   ESC : 타이틀',
                (230, 250, 255),
            )


def draw() -> None:
    """씬 렌더링"""
    ox, oy = game_framework.get_camera_offset()

    # 0. 신사 석조 안뜰 배경 렌더링 (카메라 킥/진동 ±50px 시에도 여백 노출 0%)
    bg = image_manager.get_image('bg_floor')
    if bg is not None:
        bg.draw(config.CANVAS_WIDTH // 2 + ox, config.CANVAS_HEIGHT // 2 + oy, config.CANVAS_WIDTH + 120, config.CANVAS_HEIGHT + 120)

    # 0-1. 출구 문(개방 시) 및 웨이브 소환 예고 마커 렌더링
    _draw_exit_gate(ox, oy)
    _draw_wave_telegraphs(ox, oy)

    # 1~2. 1차 조준선(항상 ON) 및 게임 월드 객체 렌더링 (카메라 오프셋 적용 후 즉시 원복)
    _shift_world_objects(ox, oy)
    try:
        if trajectory_guide and player:
            trajectory_guide.render(player, obstacles)
        game_world.render()
    finally:
        _shift_world_objects(-ox, -oy)

    # 2-1. 좌상단 세피리아풍 체력바 & 탄창 HUD 렌더링
    if player is not None:
        _draw_player_hud(player)

    # 3. 불릿타임 & 일섬 돌진 시 림버스풍 사선 시네마틱 오버레이 렌더링 (종료 직후 스피드라인 퇴장 포함)
    if player and (getattr(player, 'state', None) in (STATE_BULLET_TIME, STATE_DASH) or _dash_exit_timer > 0.0):
        _draw_cinematic_overlay(player)

    # 4. 스테이지 진행도 및 클리어/게임오버 배너 렌더링
    _draw_stage_ui()

    # 5. 일시정지 오버레이
    if _is_paused:
        _draw_pause_menu()

    # 6. 부드러운 씬 페이드 인/아웃 전환
    fade_alpha = 0.0
    if _returning_to_title >= 0.0:
        fade_alpha = max(0.0, min(1.0, 1.0 - _returning_to_title / 0.22))
    elif stage_state == 'EXITING':
        fade_alpha = max(0.0, min(1.0, 1.0 - _exiting_timer / 0.28))
    elif _fade_in_timer > 0.0:
        fade_alpha = max(0.0, min(1.0, _fade_in_timer / 0.30))

    if fade_alpha > 0.01:
        bar = image_manager.get_image('cinema_bar')
        if bar is not None:
            bar.opacify(fade_alpha)
            bar.draw(config.CANVAS_WIDTH // 2, config.CANVAS_HEIGHT // 2, config.CANVAS_WIDTH, config.CANVAS_HEIGHT)
            bar.opacify(1.0)

    pico2d.update_canvas()


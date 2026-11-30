"""
play_scene.py
메인 전투 스테이지 씬. 플레이어 및 적, 수리검 렌더링과 업데이트가 일어나는 핵심 씬입니다.
"""

from typing import Any
import math
import pico2d
from sdl2 import SDL_QUIT, SDL_KEYDOWN, SDLK_ESCAPE, SDLK_F11, SDLK_F1, SDLK_F2
import game_framework
import game_world
import sound_manager
import image_manager
from entities.player import Player, STATE_BULLET_TIME, STATE_DASH
from entities.obstacle import Obstacle
from entities.shuriken import Shuriken
from entities.enemy import Enemy, Shielder, Sniper, SniperBullet, Chaser
from ui.cursor import Cursor
from ui.trajectory import TrajectoryGuide
import config

player: Player | None = None
cursor: Cursor | None = None
trajectory_guide: TrajectoryGuide | None = None
obstacles: list[Obstacle] = []
enemies: list[Enemy] = []
show_trajectory: bool = False


def init() -> None:
    """씬 초기화: 리소스 로드 및 초기 월드 세팅"""
    global player, cursor, trajectory_guide, obstacles, enemies
    game_world.clear()
    obstacles.clear()
    enemies.clear()
    game_framework.set_time_scale(1.0)
    sound_manager.init()
    image_manager.init()

    # 시스템 기본 커서를 숨기고 인게임 크로스헤어로 대체
    pico2d.hide_cursor()

    # 인게임 커스텀 조준선 생성 (UI 레이어 등록)
    cursor = Cursor(x=960.0, y=540.0)
    game_world.add_object(cursor, game_world.LAYER_UI)

    # 수리검 투척 및 반사 궤적 가이드 생성
    trajectory_guide = TrajectoryGuide(max_bounces=config.SHURIKEN_MAX_BOUNCE)

    # 플레이어 생성 (화면 좌측 중앙 부근 스폰)
    player = Player(x=300.0, y=540.0)
    game_world.add_object(player, game_world.LAYER_PLAYER)

    # 엔티티 스폰 헬퍼
    def spawn_obstacle(x: float, y: float, w: float, h: float) -> Obstacle:
        obs = Obstacle(x=x, y=y, width=w, height=h)
        obstacles.append(obs)
        game_world.add_object(obs, game_world.LAYER_OBSTACLE)
        return obs

    def spawn_shielder(x: float, y: float, dir_x: float = -1.0, dir_y: float = 0.0) -> Shielder:
        s = Shielder(x=x, y=y, dir_x=dir_x, dir_y=dir_y, target=player)
        enemies.append(s)
        game_world.add_object(s, game_world.LAYER_ENEMY)
        return s

    def spawn_sniper(x: float, y: float, dir_x: float = -1.0, dir_y: float = 0.0) -> Sniper:
        s = Sniper(x=x, y=y, dir_x=dir_x, dir_y=dir_y, target=player)
        enemies.append(s)
        game_world.add_object(s, game_world.LAYER_ENEMY)
        return s

    def spawn_chaser(x: float, y: float, dir_x: float = -1.0, dir_y: float = 0.0) -> Chaser:
        c = Chaser(x=x, y=y, dir_x=dir_x, dir_y=dir_y, target=player)
        enemies.append(c)
        game_world.add_object(c, game_world.LAYER_ENEMY)
        return c

    # 1. 전술적 반사용 기둥(장애물) 배치
    # - 중앙 엄폐 기둥: 직사 사선을 차단하여 상하 외벽 반사를 유도하고 저격 레이저를 엄폐
    spawn_obstacle(x=720.0, y=540.0, w=80.0, h=320.0)
    # - 상단 전술 반사 기둥: 천장 및 상단 외벽 도탄 궤적으로 배후 침투 유도
    spawn_obstacle(x=1260.0, y=800.0, w=180.0, h=60.0)
    # - 하단 전술 반사 기둥: 바닥 및 하단 외벽 도탄 궤적으로 배후 침투 유도
    spawn_obstacle(x=1260.0, y=280.0, w=180.0, h=60.0)

    # 2. 적 3종(추격병·방패병·저격병) 전술 포메이션 배치
    # [전위 기동대] 고속 돌격 추격병(Chaser) 2기: 플레이어에게 고속 접근 및 불릿타임 시동 징검다리 (HP 50)
    spawn_chaser(x=920.0, y=700.0, dir_x=-1.0, dir_y=0.0)
    spawn_chaser(x=920.0, y=380.0, dir_x=-1.0, dir_y=0.0)

    # [중앙 방어선] 전위 탱커 방패병(Shielder): 저격병 앞 사선을 가로막으며 가드 (HP 140)
    spawn_shielder(x=1160.0, y=540.0, dir_x=-1.0, dir_y=0.0)

    # [후방 지원대] 후방 화력 저격병(Sniper) 2기: 붉은 조준 레이저 충전 사격 (HP 60)
    spawn_sniper(x=1600.0, y=750.0, dir_x=-1.0, dir_y=0.0)
    spawn_sniper(x=1600.0, y=330.0, dir_x=-1.0, dir_y=0.0)


def finish() -> None:
    """씬 종료: 리소스 해제 및 객체 정리"""
    global player, cursor, trajectory_guide, obstacles, enemies
    game_framework.reset_visual_effects()
    pico2d.show_cursor()
    game_world.clear()
    obstacles.clear()
    enemies.clear()
    player = None
    cursor = None
    trajectory_guide = None


def restart() -> None:
    """F1 키 입력 시 씬을 완전히 초기 상태로 리셋합니다."""
    finish()
    game_framework.set_time_scale(1.0)
    game_framework.reset_visual_effects()
    init()


def pause() -> None:
    """씬 일시정지 (서브 씬 푸시 등)"""
    pass


def resume() -> None:
    """씬 재개"""
    pass


def handle_events() -> None:
    """사용자 입력 이벤트 처리 (ESC 종료, F11 전체화면, F1 리셋, F2 궤적 표시 토글 및 플레이어 입력 전달)"""
    global player, cursor, show_trajectory
    events = pico2d.get_events()
    for event in events:
        if event.type == SDL_QUIT:
            game_framework.quit()
            continue

        if event.type == SDL_KEYDOWN:
            if event.key == SDLK_ESCAPE:
                game_framework.quit()
                continue
            elif event.key == SDLK_F11:
                game_framework.toggle_fullscreen()
                continue
            elif event.key == SDLK_F1:
                restart()
                continue
            elif event.key == SDLK_F2:
                show_trajectory = not show_trajectory
                continue

        # 커서 위치 갱신
        if cursor:
            cursor.handle_event(event)

        # 시스템 단에서 가로채지 않은 모든 이벤트(WASD, SPACE, 마우스 등)는 플레이어에게 전달
        if player:
            player.handle_event(event)


def update(scaled_dt: float, unscaled_dt: float) -> None:
    """월드 엔티티 상태 갱신 및 충돌 처리"""
    # 1. 모든 엔티티 위치 및 상태 갱신
    game_world.update(scaled_dt, unscaled_dt)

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


def _draw_bullet_time_hud(p: Player) -> None:
    """불릿타임 진입 시 화면 상단 중앙에 표시되는 시네마틱 타이머 바 HUD (PRD 3.4절)"""
    if p.bullet_time_duration <= 0.0:
        return

    ratio = max(0.0, min(1.0, p.bullet_time_timer / p.bullet_time_duration))
    cx = config.CANVAS_WIDTH / 2.0
    cy = config.CANVAS_HEIGHT - 36.0
    bar_w = 340.0
    bar_h = 8.0

    left = int(cx - bar_w / 2.0)
    right = int(cx + bar_w / 2.0)
    bottom = int(cy - bar_h / 2.0)
    top = int(cy + bar_h / 2.0)

    # 1. 배경 바 (Dark Slate)
    pico2d.draw_rectangle(left, bottom, right, top, r=15, g=25, b=38)

    # 2. 잔여 시간 채움 바 (25% 미만 잔여 시 경고 주황색 플래시, 평상시 형광 청록색)
    fill_w = bar_w * ratio
    if fill_w > 0:
        if ratio > 0.25:
            r, g, b = 0, 255, 255
        else:
            r, g, b = 255, 170, 30
        pico2d.draw_rectangle(left, bottom, int(left + fill_w), top, r=r, g=g, b=b, filled=True)

    # 3. 네온 발광 테두리
    pico2d.draw_rectangle(left - 2, bottom - 2, right + 2, top + 2, r=0, g=200, b=240)

    # 4. 좌우 날개 브래킷 < [   ] >
    pico2d.draw_line(left - 12, int(cy), left - 5, int(cy + 6), r=0, g=255, b=255)
    pico2d.draw_line(left - 12, int(cy), left - 5, int(cy - 6), r=0, g=255, b=255)
    pico2d.draw_line(right + 12, int(cy), right + 5, int(cy + 6), r=0, g=255, b=255)
    pico2d.draw_line(right + 12, int(cy), right + 5, int(cy - 6), r=0, g=255, b=255)

    # 5. 하단 중앙 다이아몬드 포인트
    pico2d.draw_rectangle(int(cx - 3), bottom - 6, int(cx + 3), bottom, r=0, g=255, b=255, filled=True)


def draw() -> None:
    """씬 렌더링"""
    pico2d.clear_canvas()

    # 0. 먹색 석조 안뜰 배경 렌더링
    bg = image_manager.get_image('bg_floor')
    if bg is not None:
        bg.draw(config.CANVAS_WIDTH // 2, config.CANVAS_HEIGHT // 2, config.CANVAS_WIDTH, config.CANVAS_HEIGHT)

    # 1. 수리검 투척 및 반사 예상 궤적 가이드 렌더링 (F2 키로 토글 가능)
    if show_trajectory and trajectory_guide and player:
        trajectory_guide.render(player, obstacles)

    # 2. 게임 월드 객체 렌더링 (장애물, 플레이어, 적, 수리검, UI)
    game_world.render()

    # 3. 불릿타임 상단 전역 타이머 바 HUD 렌더링 (PRD 3.4절)
    if player and getattr(player, 'state', None) == STATE_BULLET_TIME:
        _draw_bullet_time_hud(player)

    pico2d.update_canvas()


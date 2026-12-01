"""
pathfinding.py
1920x1080 고정 아레나용 초경량 48x27 BFS 플로우 필드(Flow Field) 길찾기 모듈.
다중 방·복도·문 구조에서 Chaser·Sniper·Shielder가 벽 뒤에 멀뚱멀뚱 서 있지 않고
문을 통과해 플레이어에게 자연스럽게 접근/사선 확보할 수 있도록 최단 경로 웨이포인트를 제공합니다.
"""

from collections import deque
import math
from typing import Any
import config

CELL_SIZE: int = 40
COLS: int = config.CANVAS_WIDTH // CELL_SIZE   # 48
ROWS: int = config.CANVAS_HEIGHT // CELL_SIZE  # 27
_INF: int = 10**9

_blocked: list[list[bool]] = [[False] * COLS for _ in range(ROWS)]
_dist: list[list[int]] = [[_INF] * COLS for _ in range(ROWS)]
_last_goal_cell: tuple[int, int] | None = None
_grid_ready: bool = False


def _world_to_cell(x: float, y: float) -> tuple[int, int]:
    cx = max(0, min(COLS - 1, int(x // CELL_SIZE)))
    cy = max(0, min(ROWS - 1, int(y // CELL_SIZE)))
    return cx, cy


def _cell_to_world(cx: int, cy: int) -> tuple[float, float]:
    return (cx * CELL_SIZE + CELL_SIZE * 0.5, cy * CELL_SIZE + CELL_SIZE * 0.5)


def build_grid(obstacles: list[Any], pad: float = 22.0) -> None:
    """스테이지 장애물 목록을 기반으로 48x27 통행 가능 그리드를 구축합니다."""
    global _blocked, _last_goal_cell, _grid_ready
    _blocked = [[False] * COLS for _ in range(ROWS)]
    for cy in range(ROWS):
        wy = cy * CELL_SIZE + CELL_SIZE * 0.5
        for cx in range(COLS):
            wx = cx * CELL_SIZE + CELL_SIZE * 0.5
            for obs in obstacles:
                if (obs.left - pad) <= wx <= (obs.right + pad) and (obs.bottom - pad) <= wy <= (obs.top + pad):
                    _blocked[cy][cx] = True
                    break
    _last_goal_cell = None
    _grid_ready = True


def _find_nearest_walkable(cx: int, cy: int) -> tuple[int, int] | None:
    if not _blocked[cy][cx]:
        return (cx, cy)
    for r in range(1, 4):
        for dy in range(-r, r + 1):
            for dx in range(-r, r + 1):
                nx, ny = cx + dx, cy + dy
                if 0 <= nx < COLS and 0 <= ny < ROWS and not _blocked[ny][nx]:
                    return (nx, ny)
    return None


def update_flow_field(target_x: float, target_y: float) -> None:
    """플레이어 위치를 기점으로 48x27 BFS 최단 거리 맵을 갱신합니다(셀 변경 시에만 재계산)."""
    global _dist, _last_goal_cell
    if not _grid_ready:
        return
    gx, gy = _world_to_cell(target_x, target_y)
    start = _find_nearest_walkable(gx, gy)
    if start is None or start == _last_goal_cell:
        return

    _last_goal_cell = start
    _dist = [[_INF] * COLS for _ in range(ROWS)]
    sx, sy = start
    _dist[sy][sx] = 0
    q: deque[tuple[int, int]] = deque([(sx, sy)])

    while q:
        cx, cy = q.popleft()
        nd = _dist[cy][cx] + 1
        # 4방향 직교 이동
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            nx, ny = cx + dx, cy + dy
            if 0 <= nx < COLS and 0 <= ny < ROWS and not _blocked[ny][nx] and _dist[ny][nx] > nd:
                _dist[ny][nx] = nd
                q.append((nx, ny))
        # 대각 이동 (양쪽 직교 셀이 모두 비어 있을 때만 허용 -> 벽 모서리 끼임 방지)
        for dx, dy in ((1, 1), (1, -1), (-1, 1), (-1, -1)):
            nx, ny = cx + dx, cy + dy
            if (
                0 <= nx < COLS and 0 <= ny < ROWS
                and not _blocked[ny][nx]
                and not _blocked[cy][nx]
                and not _blocked[ny][cx]
                and _dist[ny][nx] > nd
            ):
                _dist[ny][nx] = nd
                q.append((nx, ny))


def get_next_waypoint(x: float, y: float, lookahead: int = 2) -> tuple[float, float] | None:
    """현재 좌표 (x, y)에서 플로우 필드를 따라 플레이어 방향 다음 웨이포인트를 반환합니다."""
    if not _grid_ready or _last_goal_cell is None:
        return None
    cx, cy = _world_to_cell(x, y)
    curr = _find_nearest_walkable(cx, cy)
    if curr is None:
        return None

    cx, cy = curr
    if _dist[cy][cx] >= _INF:
        return None

    for _ in range(max(1, lookahead)):
        best_d = _dist[cy][cx]
        best_cell = (cx, cy)
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (1, -1), (-1, 1), (-1, -1)):
            nx, ny = cx + dx, cy + dy
            if 0 <= nx < COLS and 0 <= ny < ROWS and not _blocked[ny][nx]:
                if dx != 0 and dy != 0 and (_blocked[cy][nx] or _blocked[ny][cx]):
                    continue
                if _dist[ny][nx] < best_d:
                    best_d = _dist[ny][nx]
                    best_cell = (nx, ny)
        if best_cell == (cx, cy):
            break
        cx, cy = best_cell

    return _cell_to_world(cx, cy)


def clear() -> None:
    """그리드 상태 초기화"""
    global _last_goal_cell, _grid_ready
    _last_goal_cell = None
    _grid_ready = False

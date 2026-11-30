"""
game_world.py
게임 내 모든 엔티티의 레이어별 등록, 업데이트, 렌더링 및 충돌 관리를 담당하는 모듈.
"""

from typing import Any

# 레이어 정의 (숫자가 클수록 나중에 렌더링됨)
LAYER_BACKGROUND: int = 0
LAYER_OBSTACLE: int = 1
LAYER_ENEMY: int = 2
LAYER_PLAYER: int = 3
LAYER_PROJECTILE: int = 4
LAYER_UI: int = 5
LAYER_COUNT: int = 6

# 월드 내 객체 레이어 리스트
world: list[list[Any]] = [[] for _ in range(LAYER_COUNT)]


def add_object(obj: Any, layer: int) -> None:
    """지정된 레이어에 게임 객체를 추가합니다."""
    if 0 <= layer < LAYER_COUNT:
        world[layer].append(obj)


def remove_object(obj: Any) -> None:
    """월드에서 해당 객체를 제거합니다."""
    for layer in world:
        if obj in layer:
            layer.remove(obj)
            return


def clear() -> None:
    """월드의 모든 객체를 비웁니다."""
    for layer in world:
        layer.clear()


def update(scaled_dt: float, unscaled_dt: float) -> None:
    """월드의 모든 객체를 업데이트합니다."""
    for layer in world:
        for obj in layer:
            if hasattr(obj, 'update'):
                obj.update(scaled_dt, unscaled_dt)


def _depth_sort_key(obj: Any) -> float:
    """
    3/4 탑다운 원근(Y-Sorting) 깊이 정렬 키.
    화면 위쪽(Y가 클수록)에 있는 객체가 먼저(뒤에) 그려지고,
    화면 아래쪽(Y가 작을수록)에 있는 객체가 나중에(앞에) 그려집니다.
    """
    if hasattr(obj, 'bottom'):
        # 장애물(기둥/벽): 바닥과 맞닿는 하단 전면 경계선 기준
        return -float(obj.bottom)
    # 캐릭터(플레이어/적): 발밑 접촉 지점 기준
    return -(float(getattr(obj, 'y', 0.0)) - 26.0)


def render() -> None:
    """레이어 순서 및 3/4 탑다운 Y-Sorting을 적용하여 모든 객체를 렌더링합니다."""
    # 1. 배경 레이어
    for obj in world[LAYER_BACKGROUND]:
        if hasattr(obj, 'draw'):
            obj.draw()

    # 2. 사망한 적(바닥 수묵 자국)은 항상 캐릭터·기둥 아래 바닥에 렌더링
    depth_objects: list[Any] = []
    for obj in world[LAYER_ENEMY]:
        if getattr(obj, 'is_dead', False):
            if hasattr(obj, 'draw'):
                obj.draw()
        else:
            depth_objects.append(obj)

    depth_objects.extend(world[LAYER_OBSTACLE])
    depth_objects.extend(world[LAYER_PLAYER])

    # 3. Y-Sorting 깊이 순 렌더링 (기둥 뒤로 숨기 / 앞으로 나오기)
    depth_objects.sort(key=_depth_sort_key)
    for obj in depth_objects:
        if hasattr(obj, 'draw'):
            obj.draw()

    # 4. 투사체 및 UI 레이어
    for layer_idx in (LAYER_PROJECTILE, LAYER_UI):
        for obj in world[layer_idx]:
            if hasattr(obj, 'draw'):
                obj.draw()


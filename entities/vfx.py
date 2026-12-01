"""
vfx.py
카타나 제로 스타일의 타격감·속도감 연출용 경량 픽셀/라인 이펙트 모듈.
- SlashCut: 적 처치/베기 순간 화면을 가르는 고대비 흰색·청록 일섬 참격선
- DirectionalSpark: 돌진 방향으로 뿜어져 나가는 고속 불티/먹물 파편
- DustPuff: 돌진·구르기·달리기 발밑에서 뒤로 튀는 픽셀 먼지
"""

import math
import random
import pico2d
import game_world
import config


class SlashCut:
    """적을 관통하는 순간 번쩍이는 일섬 참격선"""

    def __init__(
        self,
        x: float,
        y: float,
        dir_x: float,
        dir_y: float,
        length: float = config.SLASH_CUT_LENGTH,
        duration: float = config.SLASH_CUT_DURATION,
    ) -> None:
        self.x = x
        self.y = y
        dist = math.hypot(dir_x, dir_y)
        self.dir_x = dir_x / dist if dist > 1e-5 else 1.0
        self.dir_y = dir_y / dist if dist > 1e-5 else 0.0
        self.nx = -self.dir_y
        self.ny = self.dir_x
        self.length = length
        self.duration = duration
        self.timer = duration

    def update(self, scaled_dt: float, unscaled_dt: float) -> None:
        self.timer -= unscaled_dt
        if self.timer <= 0.0:
            game_world.remove_object(self)

    def draw(self) -> None:
        prog = max(0.0, min(1.0, self.timer / max(1e-5, self.duration)))
        half_len = self.length * 0.5 * (0.65 + 0.35 * prog)
        x1 = self.x - self.dir_x * half_len
        y1 = self.y - self.dir_y * half_len
        x2 = self.x + self.dir_x * half_len
        y2 = self.y + self.dir_y * half_len

        # 외곽 청록 검기 글로우
        glow_offsets = (-2.0, -1.0, 0.0, 1.0, 2.0) if prog > 0.45 else (-1.0, 0.0, 1.0)
        for off in glow_offsets:
            ox = self.nx * off
            oy = self.ny * off
            pico2d.draw_line(
                int(x1 + ox), int(y1 + oy),
                int(x2 + ox), int(y2 + oy),
                r=0, g=int(235 * prog + 20), b=255,
            )

        # 중심 순백 코어 & 수직 임팩트 크로스 플래시 (초반 히트스톱 구간 극대화)
        if prog > 0.35:
            for off in (-1.0, 0.0, 1.0):
                ox = self.nx * off
                oy = self.ny * off
                pico2d.draw_line(
                    int(x1 + ox), int(y1 + oy),
                    int(x2 + ox), int(y2 + oy),
                    r=255, g=255, b=255,
                )
        if prog > 0.65:
            cross_len = 34.0 * prog
            pico2d.draw_line(
                int(self.x - self.nx * cross_len), int(self.y - self.ny * cross_len),
                int(self.x + self.nx * cross_len), int(self.y + self.ny * cross_len),
                r=255, g=255, b=255,
            )


class DirectionalSpark:
    """타격 방향으로 뿜어져 나가는 고속 불티/먹물 파편"""

    def __init__(
        self,
        x: float,
        y: float,
        vx: float,
        vy: float,
        duration: float = 0.22,
        color: tuple[int, int, int] = (255, 255, 210),
        drag: float = 5.5,
    ) -> None:
        self.x = x
        self.y = y
        self.vx = vx
        self.vy = vy
        self.duration = duration
        self.timer = duration
        self.color = color
        self.drag = drag

    def update(self, scaled_dt: float, unscaled_dt: float) -> None:
        self.timer -= unscaled_dt
        if self.timer <= 0.0:
            game_world.remove_object(self)
            return
        damp = max(0.0, 1.0 - self.drag * unscaled_dt)
        self.vx *= damp
        self.vy *= damp
        self.x += self.vx * unscaled_dt
        self.y += self.vy * unscaled_dt

    def draw(self) -> None:
        prog = max(0.0, min(1.0, self.timer / max(1e-5, self.duration)))
        tail_x = self.x - self.vx * 0.022 * prog
        tail_y = self.y - self.vy * 0.022 * prog
        r, g, b = self.color
        pico2d.draw_line(int(tail_x), int(tail_y), int(self.x), int(self.y), r=r, g=g, b=b)
        if prog > 0.5:
            pico2d.draw_line(int(tail_x), int(tail_y) + 1, int(self.x), int(self.y) + 1, r=r, g=g, b=b)


class DustPuff:
    """돌진·구르기·달리기 시작 시 발밑에서 뒤로 튀는 픽셀 먼지"""

    def __init__(self, x: float, y: float, vx: float, vy: float, size: float = 5.0, duration: float = 0.20) -> None:
        self.x = x
        self.y = y
        self.vx = vx
        self.vy = vy
        self.size = size
        self.duration = duration
        self.timer = duration

    def update(self, scaled_dt: float, unscaled_dt: float) -> None:
        self.timer -= unscaled_dt
        if self.timer <= 0.0:
            game_world.remove_object(self)
            return
        self.vx *= max(0.0, 1.0 - 4.5 * unscaled_dt)
        self.vy *= max(0.0, 1.0 - 4.5 * unscaled_dt)
        self.x += self.vx * unscaled_dt
        self.y += self.vy * unscaled_dt

    def draw(self) -> None:
        prog = max(0.0, min(1.0, self.timer / max(1e-5, self.duration)))
        half = max(1, int(round(self.size * 0.5 * prog)))
        ix, iy = int(self.x), int(self.y)
        shade = int(130 + 60 * prog)
        pico2d.draw_rectangle(ix - half, iy - half, ix + half, iy + half, r=shade, g=shade + 10, b=shade + 18, filled=True)


def spawn_slash_impact(x: float, y: float, dir_x: float, dir_y: float) -> None:
    """적 처치/베기 순간 참격선 + 전방 불티/먹물 파편 폭발 생성"""
    dist = math.hypot(dir_x, dir_y)
    ux = dir_x / dist if dist > 1e-5 else 1.0
    uy = dir_y / dist if dist > 1e-5 else 0.0
    base_angle = math.atan2(uy, ux)

    game_world.add_object(SlashCut(x, y, ux, uy), game_world.LAYER_PROJECTILE)

    # 전방 원뿔형 불티 스파크 (백색·청록·금색)
    spark_colors = ((255, 255, 255), (80, 245, 255), (255, 230, 130))
    for i in range(config.SLASH_SPARK_COUNT):
        ang = base_angle + random.uniform(-0.42, 0.42)
        spd = random.uniform(680.0, 1550.0)
        col = spark_colors[i % len(spark_colors)]
        dur = random.uniform(0.14, 0.24)
        game_world.add_object(
            DirectionalSpark(x, y, math.cos(ang) * spd, math.sin(ang) * spd, duration=dur, color=col),
            game_world.LAYER_PROJECTILE,
        )

    # 진홍/먹물 파편 몇 점
    for _ in range(5):
        ang = base_angle + random.uniform(-0.7, 0.7)
        spd = random.uniform(320.0, 720.0)
        game_world.add_object(
            DirectionalSpark(x, y, math.cos(ang) * spd, math.sin(ang) * spd, duration=0.22, color=(220, 45, 65), drag=7.0),
            game_world.LAYER_PROJECTILE,
        )


def spawn_dust_burst(x: float, y: float, dir_x: float, dir_y: float, count: int = 4) -> None:
    """기동(돌진·구르기·달리기) 반대 방향으로 튀는 발밑 픽셀 먼지 생성"""
    dist = math.hypot(dir_x, dir_y)
    bx = -dir_x / dist if dist > 1e-5 else -1.0
    by = -dir_y / dist if dist > 1e-5 else 0.0
    base_angle = math.atan2(by, bx)

    for _ in range(count):
        ang = base_angle + random.uniform(-0.65, 0.65)
        spd = random.uniform(70.0, 190.0)
        size = random.uniform(4.0, 7.0)
        game_world.add_object(
            DustPuff(
                x + random.uniform(-6.0, 6.0),
                y + random.uniform(-3.0, 3.0),
                math.cos(ang) * spd,
                math.sin(ang) * spd + 25.0,
                size=size,
                duration=random.uniform(0.14, 0.22),
            ),
            game_world.LAYER_PROJECTILE,
        )

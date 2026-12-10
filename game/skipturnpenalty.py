"""Optional penalty for skipping a turn without flying a mission.

When the "Skip-turn penalty (realism)" setting is on and the player passes a turn
without flying, the enemy is assumed to have kept fighting:

* Every front line at a player base is pushed part of the way back towards that
  base (by lowering the player base's strength, which is what positions the line).
* Each player base on an active front loses a random share of its front-line
  (deployed) vehicles. Reserve vehicles are not affected.

Only the player is penalised. Income and deliveries are unchanged.
"""

from __future__ import annotations

import random
from collections import Counter
from typing import TYPE_CHECKING, Optional

from game.ground_forces.ai_ground_planner import deployable_armor

if TYPE_CHECKING:
    from game import Game
    from game.dcs.groundunittype import GroundUnitType
    from game.sim import GameUpdateEvents
    from game.theater import ControlPoint, FrontLine

# Fraction of the distance between the front line and the player base that the
# front line is pushed back by.
FRONT_LINE_PUSHBACK = 0.3

# Range of the share of front-line vehicles lost, rolled once per front line.
MIN_VEHICLE_LOSS = 0.2
MAX_VEHICLE_LOSS = 0.3


def skip_turn_penalty_applies(game: Game) -> bool:
    """True if passing the current turn without flying would be penalised.

    Turn 0 ("Begin Campaign") is never penalised.
    """
    return bool(game.settings.skip_turn_penalty) and game.turn > 0


def apply_skip_turn_penalty(game: Game, events: GameUpdateEvents) -> None:
    for cp in game.theater.player_points():
        front_lines = [fl for fl in cp.front_lines.values() if fl.blue_cp is cp]
        if not front_lines:
            continue

        before = [fl.drawn_route_progress for fl in front_lines]
        _push_back_front_lines(cp, front_lines)
        for front_line in front_lines:
            front_line.update_position()
            events.update_front_line(front_line)

        losses = _commit_front_line_losses(cp, len(front_lines))

        for front_line, progress_before, lost in zip(front_lines, before, losses):
            enemy = front_line.red_cp
            moved = front_line.drawn_route_progress < progress_before - 1
            line_text = (
                f"Front line between {cp.name} and {enemy.name} pushed back "
                f"towards {cp.name}"
                if moved
                else f"Front line between {cp.name} and {enemy.name} held its ground"
            )
            vehicles = "vehicle" if lost == 1 else "vehicles"
            game.message(
                "Turn skipped",
                f"{line_text}; {lost} {vehicles} lost at {cp.name}.",
            )


def _target_strength(front_line: FrontLine) -> Optional[float]:
    """The player base strength that puts the line FRONT_LINE_PUSHBACK closer to it.

    The line sits at player_strength / (player_strength + enemy_strength) of the way
    along the route from the player base. Solving for the player strength that puts
    it at share g gives g * enemy_strength / (1 - g).

    Returns None if the line can't be moved by changing the player strength (the
    enemy base has no strength, so the line is pinned at the enemy end).
    """
    route_length = front_line.route_length
    enemy_strength = front_line.red_cp.base.strength
    if route_length <= 0 or enemy_strength <= 0:
        return None
    share = (1 - FRONT_LINE_PUSHBACK) * front_line.drawn_route_progress / route_length
    share = min(max(share, 0.0), 0.99)
    return share * enemy_strength / (1 - share)


def _push_back_front_lines(cp: ControlPoint, front_lines: list[FrontLine]) -> None:
    # All of a base's front lines share its single strength value, so with several
    # front lines we aim for the average. With one it is exact.
    targets = [t for t in (_target_strength(fl) for fl in front_lines) if t is not None]
    if not targets:
        return
    new_strength = min(cp.base.strength, sum(targets) / len(targets))
    cp.base.affect_strength(new_strength - cp.base.strength)


def _commit_front_line_losses(cp: ControlPoint, front_line_count: int) -> list[int]:
    """Removes front-line vehicles from the base. Returns the number lost per line.

    The base's deployed vehicles are shared evenly between its front lines, and each
    front line rolls its own loss share.
    """
    pool: list[GroundUnitType] = []
    for unit_type, count in deployable_armor(cp).items():
        pool.extend([unit_type] * count)
    random.shuffle(pool)

    share_per_line = len(pool) / front_line_count
    lost_per_line: list[int] = []
    lost: Counter[GroundUnitType] = Counter()
    for _ in range(front_line_count):
        fraction = random.uniform(MIN_VEHICLE_LOSS, MAX_VEHICLE_LOSS)
        count = min(round(fraction * share_per_line), len(pool))
        for _ in range(count):
            lost[pool.pop()] += 1
        lost_per_line.append(count)

    if lost:
        cp.base.commit_losses(dict(lost))
    return lost_per_line

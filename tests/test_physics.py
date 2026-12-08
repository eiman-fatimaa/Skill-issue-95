from skillissue95.physics import World
from skillissue95.config import DIFFICULTY


def test_world_tracks_personality_and_updates_bodies() -> None:
    world = World(800, 600)
    world.replace([("identity.txt", "renamed.txt")],
                  personalities={"identity.txt": "weepy"})
    assert world.bodies[0].personality == "weepy"
    world.update(1 / 60, (100, 130))
    assert world.bodies[0].stamina < 1.0


def test_hard_chase_settings_match_requested_tuning() -> None:
    world = World(800, 600)
    assert world.difficulty == "hard"
    assert world.params["flee_radius"] == 220
    assert world.params["repulsion_strength"] >= 720
    assert world.params["max_speed"] == 1400
    assert world.params["damping"] == 0.985
    assert world.params["prediction_seconds"] == 0.25
    assert set(DIFFICULTY) == {"easy", "normal", "hard"}


def test_edge_force_pushes_icons_inward_and_low_stamina_slows_fleeing() -> None:
    edge_world = World(800, 600)
    edge_world.replace([("edge.txt", "edge.txt")], positions={"edge.txt": (80, 300)})
    edge_world._step((500, 300), edge_world._fixed_dt)
    assert edge_world.bodies[0].vx > 0

    rested = World(800, 600)
    tired = World(800, 600)
    for world in (rested, tired):
        world.replace([("file.txt", "file.txt")], positions={"file.txt": (300, 300)})
    tired.bodies[0].stamina = 0.1
    rested._step((100, 300), rested._fixed_dt)
    tired._step((100, 300), tired._fixed_dt)
    assert tired.bodies[0].vx < rested.bodies[0].vx

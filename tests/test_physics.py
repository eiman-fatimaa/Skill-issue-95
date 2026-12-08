from skillissue95.physics import World


def test_world_tracks_personality_and_updates_bodies() -> None:
    world = World(800, 600)
    world.replace([("identity.txt", "renamed.txt")],
                  personalities={"identity.txt": "weepy"})
    assert world.bodies[0].personality == "weepy"
    world.update(1 / 60, (100, 130))
    assert world.bodies[0].stamina < 1.0

from luma_agent.resources import asset_path


def test_packaged_assets_exist():
    assert asset_path("luma.png").exists()
    assert asset_path("luma.ico").exists()

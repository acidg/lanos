from lanbox.gpu import display_gpu


def drm(tmp_path, **cards):
    """A /sys/class/drm with cards, each {"ids": (vendor, device), "outputs": [names]}."""
    for card, info in cards.items():
        device = tmp_path / card / "device"
        device.mkdir(parents=True)
        (device / "vendor").write_text(f"0x{info['ids'][0]}\n")
        (device / "device").write_text(f"0x{info['ids'][1]}\n")
        for name in info["outputs"]:
            (tmp_path / f"{card}-{name}").mkdir()
    return tmp_path


def test_gpu_of_the_output_is_named_by_vendor_and_device(tmp_path):
    root = drm(
        tmp_path,
        card0={"ids": ("10de", "2f58"), "outputs": []},
        card1={"ids": ("1002", "150e"), "outputs": ["eDP-1", "HDMI-A-1"]},
    )

    assert display_gpu("eDP-1", root) == "1002:150e"


def test_gpu_of_an_output_on_another_card(tmp_path):
    root = drm(
        tmp_path,
        card1={"ids": ("1002", "150e"), "outputs": ["eDP-1"]},
        card2={"ids": ("10de", "2f58"), "outputs": ["DP-3"]},
    )

    assert display_gpu("DP-3", root) == "10de:2f58"


def test_unknown_output_has_no_gpu(tmp_path):
    root = drm(tmp_path, card1={"ids": ("1002", "150e"), "outputs": ["eDP-1"]})

    assert display_gpu("DP-9", root) is None
    assert display_gpu("", root) is None

{ pkgs, ... }:
{
  imports = [
    ./hardware.nix
    ./image.nix
    ../../modules/clock.nix
    ../../modules/graphics.nix
    ../../modules/locale.nix
    ../../modules/network.nix
    ../../modules/session.nix
    ../../modules/firstboot.nix
    ../../modules/games.nix
    ../../modules/ssh.nix
    ../../modules/tuxedo.nix
  ];

  nixpkgs.hostPlatform = "x86_64-linux";
  # Needed for the full firmware set and the proprietary Nvidia drivers.
  nixpkgs.config.allowUnfree = true;

  system.nixos.distroName = "LANOS";

  boot.loader.systemd-boot.enable = true;
  # One system per stick, so older systems do not take space from the games. A bad
  # update is reverted by pushing the previous one again.
  boot.loader.systemd-boot.configurationLimit = 1;
  # Players pick their graphics driver here, so leave them time to read the menu.
  boot.loader.timeout = 10;
  # Never touch the boot order of a guest PC; the stick boots via the removable-media
  # fallback path EFI/BOOT/BOOTX64.EFI, which bootctl installs as well.
  boot.loader.efi.canTouchEfiVariables = false;
  boot.initrd.systemd.enable = true;
  # The JMicron JMS567 USB-SATA bridge (152d:0562) hangs under UAS: reads stall for
  # ~50 s until the kernel resets the device, and the whole desktop freezes with it.
  # Plain usb-storage is a little slower but stable.
  boot.kernelParams = [ "usb-storage.quirks=152d:0562:u" ];

  # Wine 11 syncs threads through /dev/ntsync. Without it every wait goes through
  # wineserver, which leaves games stalled and the GPU idle. The kernel creates the
  # device root-only, so open it to the player.
  boot.kernelModules = [ "ntsync" ];
  services.udev.extraRules = ''
    KERNEL=="ntsync", MODE="0666"
  '';

  security.rtkit.enable = true;
  services.pipewire = {
    enable = true;
    alsa.enable = true;
    alsa.support32Bit = true;
    pulse.enable = true;
  };

  # Bluetooth mice and controllers. Plasma's pairing UI (BlueDevil) comes with this.
  # Powered on at boot, since a player without a working mouse cannot switch it on.
  hardware.bluetooth = {
    enable = true;
    powerOnBoot = true;
  };

  nix.settings.experimental-features = [
    "nix-command"
    "flakes"
  ];

  # For looking things up on the web, and Kate (which includes KWrite) for editing files.
  programs.firefox.enable = true;

  environment.systemPackages = with pkgs; [
    git
    htop
    kdePackages.kate
    pciutils
    usbutils
  ];

  system.stateVersion = "26.05";
}

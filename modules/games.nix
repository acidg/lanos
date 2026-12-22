# Running games on the stick: the launcher, gamescope, and where games come from. Games
# are Nix store paths installed from the group's library, which the stick reaches over
# the LAN and trusts by its signing key.
#
# The image names no library. scripts/set-library.sh puts its URL onto a stick's ESP
# when it is flashed, so one image serves wherever the group meets.
{
  config,
  lib,
  pkgs,
  ...
}:
let
  cfg = config.lanos.library;
  lanbox = pkgs.callPackage ../pkgs/lanbox.nix { };

  espUrlFile = "/boot/lanos/library-url";
  urlFile = "/run/lanos/library-url";
  nixConfFile = "/run/lanos/library.conf";

  # The terminal shows the download progress; the choice itself is a dialog.
  manageEntry = pkgs.makeDesktopItem {
    name = "lanbox-manage";
    desktopName = "Manage Games";
    icon = "system-software-install";
    exec = "lanbox manage";
    terminal = true;
    categories = [ "Game" ];
    extraConfig."Name[de]" = "Spiele verwalten";
  };

  gamescopeEntry = pkgs.makeDesktopItem {
    name = "lanos-gamescope";
    desktopName = "Gamescope on or off";
    icon = "video-display";
    exec = "lanbox gamescope";
    categories = [ "Game" ];
    extraConfig."Name[de]" = "Gamescope an oder aus";
  };
in
{
  imports = [
    (lib.mkRemovedOptionModule [ "lanos" "library" "url" ]
      "The library URL is set per stick when it is flashed, see scripts/set-library.sh."
    )
  ];

  options.lanos.library.publicKey = lib.mkOption {
    type = lib.types.nullOr lib.types.str;
    default = null;
    description = "Key the library signs packages with; the stick accepts no other.";
  };

  config = lib.mkMerge [
    {
      programs.gamescope.enable = true;
      # gamescope starts MangoHud's mangoapp for games with an fps counter; the frame
      # rate alone covers less of the game than MangoHud's default statistics.
      environment.systemPackages = [
        lanbox
        pkgs.mangohud
        gamescopeEntry
      ];
      environment.sessionVariables.MANGOHUD_CONFIG = "fps_only";

      # A shortcut on the player's desktop, copied like the one for Manage Games below.
      systemd.services.lanos-gamescope-shortcut = {
        description = "Put the gamescope shortcut on the player's desktop";
        wantedBy = [ "multi-user.target" ];
        serviceConfig = {
          Type = "oneshot";
          RemainAfterExit = true;
        };
        script = ''
          install -d -o player -g users /home/player/Desktop
          install -m 755 -o player -g users \
            ${gamescopeEntry}/share/applications/lanos-gamescope.desktop \
            /home/player/Desktop/lanos-gamescope.desktop
        '';
      };

      # Installed packages link here, writable per-stick game state lives in instances.
      systemd.tmpfiles.rules = [
        "d /games/packages 0755 player users -"
        "d /games/instances 0755 player users -"
      ];
    }

    (lib.mkIf (cfg.publicKey != null) {
      environment.systemPackages = [ manageEntry ];

      # A shortcut on the player's desktop; the games add theirs when they are installed.
      # Copied on every boot so that it follows the system, and made executable because
      # the desktop does not start shortcuts that are not.
      systemd.services.lanos-manage-shortcut = {
        description = "Put the Manage Games shortcut on the player's desktop";
        wantedBy = [ "multi-user.target" ];
        serviceConfig = {
          Type = "oneshot";
          RemainAfterExit = true;
        };
        script = ''
          install -d -o player -g users /home/player/Desktop
          install -m 755 -o player -g users \
            ${manageEntry}/share/applications/lanbox-manage.desktop \
            /home/player/Desktop/lanbox-manage.desktop
        '';
      };

      # Only the library: a party has no internet, and the library holds the complete
      # closure of the system and every game. Its URL comes from the ESP at boot; a
      # missing include file leaves the stick without any substituter.
      nix.settings.substituters = lib.mkForce [ ];
      nix.settings.trusted-public-keys = [ cfg.publicKey ];
      nix.extraOptions = "!include ${nixConfFile}";

      # The ESP is readable by root only, so the launcher reads a world-readable copy.
      systemd.services.lanos-library = {
        description = "Provide the game library URL from the ESP";
        wantedBy = [
          "multi-user.target"
          "nix-daemon.service"
        ];
        before = [ "nix-daemon.service" ];
        unitConfig = {
          ConditionPathExists = espUrlFile;
          RequiresMountsFor = "/boot";
        };
        serviceConfig.Type = "oneshot";
        script = ''
          url=$(tr -d '[:space:]' < ${espUrlFile})
          mkdir -p /run/lanos
          printf '%s\n' "$url" > ${urlFile}
          printf 'substituters = %s\n' "$url" > ${nixConfFile}
        '';
      };

      # Resolves the master's name.local without DNS on the party LAN.
      services.avahi = {
        enable = true;
        nssmdns4 = true;
      };
    })
  ];
}

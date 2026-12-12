# Icons for a game's menu entry and desktop shortcut: the game's own instead of a generic
# one. Both take the largest image of an icon and return it as a PNG.
{ pkgs }:
let
  extractLargest = ''
    mkdir png
    icotool --extract --output=png "$1"
    # The largest file is the highest resolution.
    cp "$(ls -S png/*.png | head -n 1)" "$out"
  '';
in
{
  # From a Windows program, e.g. exe = "''${files}/game.exe"; takes its first icon.
  fromExe =
    {
      # The game's name, for the name of the result.
      name,
      exe,
    }:
    pkgs.runCommand "${name}-icon.png" { nativeBuildInputs = [ pkgs.icoutils ]; } ''
      mkdir icons
      wrestool --extract --type=14 --output=icons "${exe}"
      first=$(ls icons/*.ico | head -n 1)
      [ -n "$first" ] || { echo "no icon in ${exe}" >&2; exit 1; }
      set -- "$first"
      ${extractLargest}
    '';

  # From an .ico file, e.g. one in the source of an engine port.
  fromIco =
    {
      name,
      ico,
    }:
    pkgs.runCommand "${name}-icon.png" { nativeBuildInputs = [ pkgs.icoutils ]; } ''
      set -- "${ico}"
      ${extractLargest}
    '';
}

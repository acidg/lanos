# TUXEDO (Clevo) laptops: the firmware keeps the power mode last set by TUXEDO's
# Control Center. In "quiet" or "power saving" a TUXEDO Gemini Gen3 held its Ryzen 9
# 7945HX at ~550 MHz under load, whatever Linux asked for. Select "performance" at boot.
# On other PCs the drivers find no TUXEDO hardware and do nothing.
{ pkgs, ... }:
let
  # Ioctls of tuxedo-drivers' src/tuxedo_io/tuxedo_io_ioctl.h; profile ids as in
  # tuxedo-rs: 0 quiet, 1 power saving, 2 performance, 3 entertainment.
  setPerformance = pkgs.writeCBin "lanos-tuxedo-performance" ''
    #include <fcntl.h>
    #include <stdint.h>
    #include <stdio.h>
    #include <sys/ioctl.h>
    #include <unistd.h>

    #define R_HWCHECK_CL _IOR(0xEC, 0x05, int32_t *)
    #define W_CL_PERF_PROFILE _IOW(0xEE, 0x15, int32_t *)

    int main(void) {
      int fd = open("/dev/tuxedo_io", O_RDWR);
      if (fd < 0) { perror("/dev/tuxedo_io"); return 1; }
      /* clevo_acpi and clevo_wmi may bind shortly after tuxedo_io. */
      int32_t clevo = 0;
      for (int i = 0; i < 20 && clevo != 1; i++) {
        if (ioctl(fd, R_HWCHECK_CL, &clevo) < 0) { perror("hwcheck"); return 1; }
        if (clevo != 1) usleep(250000);
      }
      if (clevo != 1) { puts("no Clevo interface, leaving the power mode alone"); return 0; }
      int32_t profile = 2;
      if (ioctl(fd, W_CL_PERF_PROFILE, &profile) < 0) { perror("set profile"); return 1; }
      puts("power mode set to performance");
      return 0;
    }
  '';
in
{
  hardware.tuxedo-drivers.enable = true;

  # tuxedo_io loads by WMI alias on TUXEDO hardware only; start when its device appears.
  services.udev.extraRules = ''
    KERNEL=="tuxedo_io", TAG+="systemd", ENV{SYSTEMD_WANTS}+="lanos-tuxedo-performance.service"
  '';

  systemd.services.lanos-tuxedo-performance = {
    description = "Set TUXEDO laptops to the performance power mode";
    serviceConfig = {
      Type = "oneshot";
      ExecStart = "${setPerformance}/bin/lanos-tuxedo-performance";
    };
  };
}

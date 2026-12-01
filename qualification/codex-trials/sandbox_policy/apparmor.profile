#include <tunables/global>

profile deploom-codex-native-v1 flags=(attach_disconnected,mediate_deleted) {
  #include <abstractions/base>

  network,
  capability,
  file,
  # Host (privileged) processes may send signals to container processes.
  signal (receive) peer=unconfined,
  # runc may send signals to container processes (for "docker stop").
  signal (receive) peer=runc,
  # crun may send signals to container processes (for "docker stop" when used with crun OCI runtime).
  signal (receive) peer=crun,
  # Container processes may send signals amongst themselves.
  signal (send,receive) peer=deploom-codex-native-v1,

  deny @{PROC}/* w,   # deny write for all files directly in /proc (not in a subdir)
  # deny write to files not in /proc/<number>/** or /proc/sys/**
  deny @{PROC}/{[^1-9],[^1-9][^0-9],[^1-9s][^0-9y][^0-9s],[^1-9][^0-9][^0-9][^0-9/]*}/** w,
  deny @{PROC}/sys/[^k]** w,  # deny /proc/sys except /proc/sys/k* (effectively /proc/sys/kernel)
  deny @{PROC}/sys/kernel/{?,??,[^s][^h][^m]**} w,  # deny everything except shm* in /proc/sys/kernel/
  deny @{PROC}/sysrq-trigger rwklx,
  deny @{PROC}/kcore rwklx,

  # bubblewrap stages a new root in /tmp, then builds it under /newroot.
  mount options in (rslave,silent) -> /,
  mount fstype=tmpfs options=(nosuid,nodev) -> /tmp/,
  mount options=rbind /tmp/newroot/ -> /tmp/newroot/,
  pivot_root oldroot=/tmp/oldroot/ /tmp/,

  mount fstype=tmpfs options=(nosuid,nodev) -> /newroot/{,dev/},
  mount fstype=tmpfs options=(nosuid,nodev) -> /newroot/tmp/codex-daemon-[0-9]*/,
  mount fstype=tmpfs options=(nosuid,nodev) -> /newroot/{workspace,cache,tmp}/{.git,.agents,.codex,.aws}/,
  mount fstype=proc options=(nosuid,noexec,nodev) -> /newroot/proc/,
  mount fstype=devpts options=(nosuid,noexec) -> /newroot/dev/pts/,
  mount options in (bind,rbind) /oldroot/{,**} -> /newroot/{,**},
  mount options=rbind /newroot/proc/{sys,sysrq-trigger,irq,bus}{,/} -> /newroot/proc/{sys,sysrq-trigger,irq,bus}{,/},
  mount options=rbind /bindfile?????? -> /newroot/{workspace,cache,tmp}/{.git,.agents,.codex,.aws},
  remount options in (bind,silent,ro,nosuid,nodev,noexec,noatime,nodiratime,relatime) /newroot/{,**},

  mount options in (rprivate,silent) -> /oldroot/,
  umount /oldroot/,
  pivot_root oldroot=/newroot/ /newroot/,
  umount /,

  deny /sys/[^f]*/** wklx,
  deny /sys/f[^s]*/** wklx,
  deny /sys/fs/[^c]*/** wklx,
  deny /sys/fs/c[^g]*/** wklx,
  deny /sys/fs/cg[^r]*/** wklx,
  deny /sys/firmware/** rwklx,
  deny /sys/devices/virtual/powercap/** rwklx,
  deny /sys/kernel/security/** rwklx,

  # suppress ptrace denials when using 'docker ps' or using 'ps' inside a container
  ptrace (trace,read,tracedby,readby) peer=deploom-codex-native-v1,
}

# WALT task rule reconstruction

This is an experimental source build. Do not load or flash it. The [scheduler notes](SCHEDULER.md) describe the inputs. The live snapshots came from 6.12.38 OP-WILD. All visible task rule fields were zero. The reconstruction uses the 6.12.23 build and the pinned vendor_boot sched-walt.ko. No active vendor rule has been observed on the phone.

## What the build does

| Attribute | Reconstructed behavior |
| --- | --- |
| sched_affinity_ctrl | Accepts a thread ID and eight-bit mask separated by @. Zero ID removes the thread named by the second field, or clears all if both are zero. Updates use the existing slot, insertions advance a 100-slot ring. |
| sched_prio_adjusted_info | Stores group ID, creator thread ID, original class, static priority and optional affinity. Matches the new thread's group and creator. A matching FIFO or RR child can return to normal scheduling on resume. |
| sched_class_persisted | Parses one group ID, a count and up to ten thread-name, class and priority triples. Reports the ID and count. The decision tests require exact names, recent arrival and accumulated runtime above the active window. No automatic class promotion is registered. |

All three handlers require CAP_SYS_NICE in addition to the sysfs permissions. Empty tables do not initiate CPU or priority changes. The first four entries of the affinity and priority tables are visible, matching the reference formatting. A zero readout of these entries alone cannot prove that the other 96 slots are empty.

## Evidence and differences

- Affinity. Stock store at .text+0x3da30 and change_affinity at 0x3c3e4 support assignment and release. The reference callback at 0x3ccbc can set the early return flag. In ZTE's kernel/sched/syscalls.c that return precedes security_task_setscheduler. The reconstruction leaves the syscall path intact. A privileged sysfs assignment uses set_cpus_allowed_ptr, limited to the saved mask and current cpuset. On release it checks the thread's start time and only attempts restoration when the observed mask still equals the applied one. There is no continuous reassertion or background retry. Concurrent changes between the snapshot and setter remain untested.
- Priority. The reference store at 0x3d5b0 accepts classes 0, 3 and 7 and static priorities 101 through 140. The candidate clears the entire table on reset. The stock bulk clear uses 500 bytes of a 2000-byte table. The fork check at 0x3cdac identifies application UIDs starting at 10000. At 0x3bb68 a matching creator triggers child restoration. The stock code builds and frees a temporary affinity mask in this path without applying it. The candidate likewise leaves the child's affinity alone. It limits restoration to FIFO/RR application threads and uses checked sched_setattr from child task work. Nice values use priority minus 120, bounded to 19. Permission failures leave the existing class in place. This changes timing and can reject requests handled by the vendor worker.
- Persistence. The stock store at 0x3e104 uses @ between records and a colon inside a thread record. The worker at 0x3b32c checks names and timing. Its queue helper at 0x3b15c is referenced by nbia_android_rvh_wakeup_success at 0x3bde8. The only located relocation to that callback was unwind metadata. No direct branch, registration or export was identified. The tests exercise the matching logic offline. Enabling forced scheduling on every wake would introduce an unverified policy.
- Seven additional imports remain. Four serve the permission, cpuset, checked scheduler and task-work paths. The other three come from scheduler class support and sorting. The reference's early affinity hook, sched_set_normal and strncpy are absent. The candidate uses bounded parsing. The full comparison must continue to report differences.

## Gaming capture and queued work

The 90-second OP-WILD poll yielded 45 complete samples. All 135 readouts matched the reconstructed initial state. The first four affinity and priority slots stayed zero and the persistence file reported zero for both fields. The two- or three-second intervals can miss short changes. Neither the remaining 96 slots nor game activity are reported by this poll. These results do not establish stock runtime behavior or rule out other performance controls.

A reconstruction-specific safeguard rechecks the selected priority slot when deferred child work starts. Deletion, replacement and clearing followed by reuse invalidate the queued generation. This does not cancel a scheduler call already in progress. Host tests cover these cases along with permission denial and valid restoration. No scheduling defaults changed.

To compare a local capture made with the three-file polling command, pass its path as the only argument. The raw file stays outside Git.

```bash
bash nx809j/qcom/perf/test.sh /path/to/NX809J-gaming-scheduler.txt
```

After host tests pass, the comparison returns 0 for the empty baseline, 1 for changed readouts and 2 for an incomplete polling record. A synthetic single-field change and a truncated final record exercised the two nonzero cases. An active record calls for review and does not by itself indicate a driver failure.

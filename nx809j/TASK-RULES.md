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

- Affinity. Stock store at .text+0x3da30 and change_affinity at 0x3c3e4 support assignment and release. The reference callback at 0x3ccbc can set the early return flag. In ZTE's kernel/sched/syscalls.c that return precedes security_task_setscheduler. The reconstruction leaves the syscall path intact. A privileged sysfs assignment uses set_cpus_allowed_ptr, limited to the saved mask, current cpuset and any explicit user mask. On release it checks the thread's start time and only attempts restoration when the effective mask still equals the applied one and the explicit user mask has not changed. There is no continuous reassertion or background retry. Concurrent changes between the snapshot and setter remain untested.
- Priority. The reference store at 0x3d5b0 accepts classes 0, 3 and 7 and static priorities 101 through 140. The candidate clears the entire table on reset. The stock bulk clear uses 500 bytes of a 2000-byte table. The fork check at 0x3cdac identifies application UIDs starting at 10000. At 0x3bb68 a matching creator triggers child restoration. The stock code builds and frees a temporary affinity mask in this path without applying it. The candidate likewise leaves the child's affinity alone. It limits restoration to FIFO/RR application threads and uses checked sched_setattr from child task work. Nice values use priority minus 120, bounded to 19. Permission failures leave the existing class in place. This changes timing and can reject requests handled by the vendor worker.
- Persistence. The stock store at 0x3e104 uses @ between records and a colon inside a thread record. The worker at 0x3b32c checks names and timing. Its queue helper at 0x3b15c is referenced by nbia_android_rvh_wakeup_success at 0x3bde8. The only located relocation to that callback was unwind metadata. No direct branch, registration or export was identified. The tests exercise the matching logic offline. Enabling forced scheduling on every wake would introduce an unverified policy.
- Six additional imports remain. Four serve the permission, cpuset, checked scheduler and task-work paths. The other two come from scheduler class support. The reference's early affinity hook, sched_set_normal and strncpy are absent. The candidate uses bounded parsing. The full comparison must continue to report differences.

## Class persistence replay

The host harness models the same-group application checks in q_scp_work at 0x3b15c and the state at task offset 0xed8 in scp_work. The model treats the value compared at 0x3b3c8 as a rule version. It remembers misses, including insufficient activity, until the version changes. A previously matched real-time thread skips repeat work for the same version. On a version change it enters a release state. The replay waits for both observed priorities to reach at least 100 before clearing that state.

There are two child restoration calls in nbia_wakeup_new_task. The first at 0x3bbd8 uses the saved parent priority at offset 0xedc for a matched application parent when both threads use FIFO or RR. The second at 0x3bcd0 uses the explicit creator table. The host replay covers the first decision across 64 policy pairs. Only the explicit table drives child restoration in the kernel candidate. No private offsets are dereferenced by the reconstruction. The replay models selected decisions and does not establish callback registration, scheduler success or on-device timing.

## Gaming capture and queued work

The 90-second OP-WILD poll yielded 45 complete samples. All 135 readouts matched the reconstructed initial state. The first four affinity and priority slots stayed zero and the persistence file reported zero for both fields. The two- or three-second intervals can miss short changes. Neither the remaining 96 slots nor game activity are reported by this poll. These results do not establish stock runtime behavior or rule out other performance controls.

A reconstruction-specific safeguard rechecks the selected priority slot when deferred child work starts. Deletion, replacement and clearing followed by reuse invalidate the queued generation. A change to the child’s FIFO/RR policy or real-time priority before dispatch also cancels restoration. These checks compare snapshots and cannot detect a change followed by a return to the same values. This does not cancel a scheduler call already in progress. Host tests cover these cases along with permission denial and valid restoration. No scheduling defaults changed.

To compare a local capture made with the three-file polling command, pass its path as the only argument. The raw file stays outside Git.

```bash
bash nx809j/qcom/perf/test.sh /path/to/NX809J-gaming-scheduler.txt
```

After host tests pass, the comparison returns 0 for the empty baseline, 1 for changed readouts and 2 for an incomplete polling record. A synthetic single-field change and a truncated final record exercised the two nonzero cases. An active record calls for review and does not by itself indicate a driver failure.

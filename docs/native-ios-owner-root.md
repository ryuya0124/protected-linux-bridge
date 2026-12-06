# Explicit native owner-root policy

This developer-only checkpoint separates two independent decisions after the
original iPadOS main root is mounted read-only:

1. Apple's unchanged `FSIOC_KERNEL_ROOTAUTH` result.
2. An explicit owner policy for one pinned, measured research image.

It does not call the owner decision Apple authentication, synthesize an IM4M,
or enable the mode in the released app. The normal observation profile still
records Apple's result and shuts its own guest down.

## Authorization boundary

The owner profile can only be built from a completed mounted-root binding
trial. The builder re-runs the strict evidence parser over that trial rather
than accepting a saved boolean. At the live BSD authorization boundary it
requires all of the following again:

- Apple's actual error remains `EAUTH` (80).
- The mounted filesystem is APFS and read-only.
- The actual mounted device has exactly one matching `IOMedia`.
- Its UUID is the pinned main-root UUID.
- Its bounded provider chain reaches the exact verified block instance.
- The block policy remains online, valid and unpoisoned, with authenticated
  private-copy reads already delivered.
- Wrong-UUID, different-device and invalid-device controls all refuse.

Failure records a refusal, takes the diagnostic device offline and stops the
guest. The owner result is kept separately; Apple's errno is never rewritten.
Immediately after the BSD gate accepts the distinct owner decision, the driver
checks the live verification counters and poison/failure state again. Every
subsequent storage delivery continues through the same fail-closed SHA-256
verified private-copy path.

The mode deliberately leaves `XNU_OWNER_ROOT_AUDIT`, `XNU_OWNER_ROOT_TRUST`,
`XNU_VERIFIED_ROOT_PROBE` and `XNU_NATIVE_VIRTIO_BLOCK` disabled. Those switches
select a different upstream path that this project has not qualified.

## Device result, 2026-10-24

One fresh, boot-bound trial reached the explicit owner gate on the Galaxy S26
Ultra. Apple's root-auth result remained 80. The mounted-root check was still
127/127, all three negative controls still refused (7/7), and the gate observed
69 authenticated chunk loads / 330 page deliveries with no post-gate integrity
failure. These counters include repeat reads and do not represent full-disk
coverage.

The kernel then attempted the real `/sbin/launchd`. It did not establish user
space or an iOS boot. The original XNU compressed-file path reported that
compression type 4 had no registered decoder, returned errno 45, and panicked
when process 1 could not be loaded. The 45-second owned supervisor stopped the
VMM. This trial therefore has no normal guest-shutdown claim. Host postflight
still matched the same Android boot, core processes, trusted VM, SELinux state,
taint, six `never` shmem policies and original-disk metadata identities.

The error is specific evidence for a missing original filesystem-compression
component. It is not evidence that ARM64 instructions, signing, dyld, SystemOS,
Data, graphics or input are working. Those later boundaries remain unverified.

## Original type-4 decoder follow-up

Offline prelink analysis found the unchanged original
`com.apple.AppleFSCompression.AppleFSCompressionTypeZlib` component in the same
kernelcache. Adding it to the existing APFS closure selects 13 original Apple
components in total. The prelinker preserved every selected component's
executable-byte digest, the original kernelcache digest and the two recognized
Zlib inline-data pools. No decompression success stub or filesystem rewrite is
used.

The resulting 63,475,712-byte kernel payload fits the existing 64 MiB read-only
FAT diagnostic medium. A fresh device trial logged the original component's
start and `load succeeded`, then reached the real `/sbin/launchd` load without
the prior unregistered-type-4 message or errno 45. The unchanged root binding,
Apple errno 80 and 69/330 verified-read counters were observed again.

That trial then took a kernel data abort in
`accelerate_entitlement_queries()` while `ubc_cs_blob_add()` was loading the
launchd code signature. The fault address was NULL + `0x1a0`; the corresponding
source dereferences the AMFI OSEntitlements interface there. The original AMFI
component was not in the 13-component candidate, so this is a distinct missing
initialization boundary. The guest panicked and the supervisor stopped the VMM;
host postflight matched. No launchd completion, normal guest shutdown, user
space or iOS boot is claimed.

Offline dependency closure for adding unchanged original
`com.apple.driver.AppleMobileFileIntegrity` selects 15 components: the prior 13,
AMFI and `ApplePMGR`. The 63,504,384-byte candidate still fits the existing
medium and preserves original executable bytes. A fresh trial without the
required early-initializer metadata panicked during AMFI startup, before root
mounting. The faulting PC and LR were in original AMFI code and the fault address
was in AMFI `__DATA_CONST`; XNU reported an unexpected write fault in the static
kernel region. The supervisor stopped the VMM and host postflight matched.

This result matches the documented native-prelink ordering requirement: AMFI's
original initializer at `0xfffffff005ab4ae0` must run before MAC policy lockdown.
The native kernel contains the dedicated versioned early-security-init ABI. The
prelink tool validates that the component is an Apple security extension and
that the supplied address is aligned, inside its original RX/non-writable code,
and safely slides to `0xfffffff004ab4ae0`. An offline 15-component candidate
with this metadata preserves all original executable digests. It is a request
to execute original initialization code at the correct phase, not an AMFI result
override.

A separate fresh device trial then exercised that early initializer. The
unchanged original AMFI component started successfully, loaded its real MAC
policy, detected that it was running in a VM and selected its own developer-mode
path because protected data was unavailable. The mounted-root checks then again
passed 127/127 with all negative controls at 7/7, Apple's root-auth result stayed
80, and the separate owner decision accepted the pinned image after 69 verified
chunk loads / 330 page deliveries. The earlier AMFI NULL-interface and
`__DATA_CONST` write faults, and the missing type-4 decoder error, were absent.

`launchd` still did not execute. Its code-signature check panicked while taking
the trust-cache runtime RW lock because that lock had never been initialized.
Symbolization led from `mac_vnode_check_signature()` through the unchanged AMFI
`query_trust_cache()` path to `lck_rw_lock_shared()`. Source review then found
that this project's BCM2837-compatible XNU build deliberately skipped both
`trust_cache_runtime_init()` and `load_static_trust_cache()` unless
`XNU_NATIVE_TRUST_CACHE` was enabled. The failing kernel was compiled with that
switch disabled.

The next candidate enables this existing XNU startup sequence. It does not add a
trust-cache entry, replace AMFI, force a signature result, or claim Apple
authentication. A new build must prove the `startup.o` compile definition and
the versioned native trust-cache marker before it can be dispatched under a new
nonce. Until that separate trial completes, launchd return, user space and iOS
boot remain unverified.

## Native trust-cache runtime result

A fresh build compiled XNU startup with `XNU_NATIVE_TRUST_CACHE=1`. Its object
recipe and linked symbols proved that the real `trust_cache_runtime_init()` and
`load_static_trust_cache()` path was present. A nonce-bound hardware trial then
repeated the mounted-root binding checks, retained Apple's root-auth errno 80,
accepted the separate owner policy and delivered the same 69 verified chunk
loads / 330 page deliveries without a later integrity failure. The earlier
uninitialized RW-lock panic was absent.

That kernel had no external trust-cache modules in its device tree. Original
AMFI consequently classified `/sbin/launchd` and `/usr/lib/dyld` as ad-hoc and
rejected their CT policy. XNU later panicked after an unexpected SIGKILL of
launchd. The supervisor stopped the VMM at its deadline and host postflight
matched. This result qualifies trust-cache runtime initialization only; it does
not qualify process execution or Apple trust.

## Original static and System trust-cache result

The next trial supplied the two unchanged trust-cache members selected by the
same iPad restore manifest: `StaticTrustCache` and
`Cryptex1,SystemTrustCache`. Their original module digests, total bundle digest
and offset table were checked before dispatch. The bundle contains the exact
launchd and dyld CDHashes once each and contains no owner-added entry. DarwinBoot
placed this bundle in the ordinary `/chosen/memory-map/TrustCache` handoff; XNU
loaded both modules through its existing trust-cache loader.

On hardware, original AMFI reported that it attempted and completed loading two
external trust-cache modules. The previous unsuitable-CT messages, launchd
signature error, dyld signature error and trust-cache lock panic were all
absent. `load_init_program()` attempted the real `/sbin/launchd` and returned
zero. The root gate still recorded Apple errno 80 separately, binding 127/127,
negative controls 7/7 and owner acceptance after 69/330 verified reads. No
post-gate storage-integrity failure or guest panic was recorded during the
45-second observation.

The next visible boundary was the dyld shared region:

```text
shared_region: [1(launchd)] check_np(...) vm_shared_region_start_address() failed
```

This is not proof that launchd reached `main`, that any user-space instruction
completed, or that iOS booted. It shows that the real init exec path accepted
the file and returned success, then lacked the SystemOS/dyld shared-cache
environment expected by this release. The supervisor reached its diagnostic
deadline; normal guest shutdown is not claimed. Host postflight again matched
the same Android boot, core processes, trusted VM, SELinux state, taint, six
`never` shmem policies and original-disk metadata identities.

## Separate verified SystemOS result

The exact `Cryptex1,SystemOS` member was fetched with Apple CDN range requests,
ZIP CRC, both restore-identity SHA-384 values and a pinned SHA-256. The unchanged
3,303,014,400-byte APFS image is attached as a third crosvm block and remains
separate from the main root. Its independent fail-closed table uses 32 KiB
chunks: 100,800 rows, 3,225,600 bytes and SHA-256
`eb7f42fdb968d7a8fe0c842d4609d214432e9d425a409d046ed37ca62ca0e943`.
The main-root table retains its established 16 KiB geometry.

The first three-disk preparation accidentally enlarged the synthetic boot FAT
to 96 MiB. The fixed UEFI loader correctly refused it as compromised before
entering XNU because this firmware contract requires exactly 64 MiB. A fresh
preparation restored 64 MiB. XNU, ADT, the two original trust caches and
DarwinBoot occupy 66,841,124 bytes and leave 116,736 bytes free; `fsck.fat`
passes. No firmware contract was weakened.

A fresh hardware trial then found all three exact block capacities. The
SystemOS transport opened its own virtqueue and 8 KiB DMA slice, qualified the
32 KiB table, mounted the expected UUID read-only as APFS and completed the
owner mount checks. Main-root binding remained 127/127 with 7/7 negative
controls, Apple's root-auth result remained errno 80, and the separate owner
decision remained explicit. The original two trust caches loaded and the real
launchd exec returned zero. There was no guest panic and the Android host
postflight matched.

The earlier interpretation of the following line as a failure to enter user
space was too strong:

```text
shared_region: [1(launchd)] check_np(...) vm_shared_region_start_address() failed
```

XNU returns `ENOMEM` here when the new shared region has no first mapping. Its
own `shared_region_check_np()` contract tells dyld to map the cache next. The
PID-1 dyld had to execute user-space instructions to issue this syscall. This
does not prove launchd reached `main`, that the cache mapped, or that iOS booted.

Enabling the existing authenticated owner-cache startup bit did not change the
line. Read-progress instrumentation then showed only 16 verified SystemOS
chunks and 93 delivered pages in the non-union run. A read-only native union
composition increased that to 32 chunks and 125 pages, but still did not begin
the multi-gigabyte cache read. This is metadata/path activity, not cache mapping.
The remaining known boundary is XNU's shared-cache carrier-volume policy: the
cache file is on the independently mounted SystemOS volume rather than the
process root or standard preboot carrier. Any follow-up must preserve the exact
Apple signature results and authorize only the separately verified read-only
root/SystemOS devices, exact UUIDs and exact cache parent path. A generic
carrier bypass is forbidden.

## Reproduction boundaries

Use a new nonce, kernel, runner and device directory for every dispatch. Keep
the 512 MiB / one-vCPU / 32 MiB static non-executable DMA profile, 2.5 GiB start
and 1.5 GiB runtime memory floors, 45-second supervisor, six unchanged shmem
policies, durable local/device spent receipts and full host pre/postflight.
Move the already-hashed read-only research image between consumed trial
directories rather than making another multi-gigabyte copy, and hash it again
before launch.

The original Android and Debian disks remain detached. This diagnostic does not
write the Apple main-root image, Android partitions, host kernel, SELinux policy,
AVB, dm-verity or Gunyah protections. It never reboots Android.

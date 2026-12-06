/* MIT. Persistent read-only PCI transport for isolated storage diagnostics.
 * Host-visible descriptors/data remain entirely in the exclusive shared tail.
 */
#define PLB_PCI_RECEIPT_PREFIX "PLB_XNU_MEDIA"
#include "xnu_pci_support.h"
#include "BridgePciMediaDevice.h"

#ifndef PLB_PCI_DATA_BYTES
#define PLB_PCI_DATA_BYTES 2097152
#endif
#if PLB_PCI_DATA_BYTES != 2097152 && PLB_PCI_DATA_BYTES != 10485760 &&                             \
    !(defined(PLB_PCI_MAIN_ROOT) && PLB_PCI_DATA_BYTES == 6077580800ULL)
#error "Only exact separately pinned diagnostic disks are supported"
#endif

struct plb_media_slot {
    volatile uint8_t *config;
    struct bridge_mappings mappings;
    struct plb_vpci_queue queue;
    bool attempted;
    bool online;
    bool touched_queue;
    uint64_t requests;
};

static struct plb_media_slot devices[2];

static bool role_valid(enum plb_media_role role) {
    return role == PLB_MEDIA_ROOT
#if defined(PLB_PCI_SYSTEMOS)
           || role == PLB_MEDIA_SYSTEM
#endif
        ;
}

static uint64_t role_bytes(enum plb_media_role role) {
#if defined(PLB_PCI_SYSTEMOS)
    if (role == PLB_MEDIA_SYSTEM) {
        return PLB_SYSTEM_IMAGE_BYTES;
    }
#endif
    return PLB_PCI_DATA_BYTES;
}

static bool allowed_capacity(uint64_t sectors) {
    uint64_t bootSectors = 131072;
    if (sectors == bootSectors || sectors == PLB_PCI_DATA_BYTES / 512) {
        return true;
    }
#if defined(PLB_PCI_SYSTEMOS)
    return sectors == PLB_SYSTEM_IMAGE_BYTES / 512;
#else
    return false;
#endif
}

bool plb_media_device_close_for(enum plb_media_role role) {
    if (!role_valid(role)) {
        return false;
    }
    struct plb_media_slot *device = &devices[role];
    device->online = false;
    bool reset = !device->touched_queue || plb_vpci_reset(&device->queue);
    if (!reset) {
        /* Do not recycle shared DMA or MMIO while the device may still use it.
         * The diagnostic will power off its own guest; its VMM owns teardown. */
        return false;
    }
    if (device->queue.dma) {
        unmap_region(device->queue.dma, device->queue.dma_bytes);
        device->queue.dma = NULL;
    }
    for (unsigned i = 0; i < 3; i++) {
        if (device->mappings.regions[i]) {
            unmap_region(device->mappings.regions[i], device->mappings.sizes[i]);
            device->mappings.regions[i] = NULL;
        }
    }
    if (device->config) {
        unmap_region(device->config, 0x10000);
        device->config = NULL;
    }
    device->touched_queue = false;
    return true;
}

bool plb_media_device_open_for(enum plb_media_role role) {
    if (!role_valid(role)) {
        return false;
    }
    struct plb_media_slot *device = &devices[role];
    uint64_t expected_bytes = role_bytes(role);
    if (device->attempted) {
        return false;
    }
    device->attempted = true;
    uint64_t cam[2], windows[4], shared[2];
    if (!dt_values("reg", cam, sizeof(cam)) ||
        !dt_values("pci-apertures", windows, sizeof(windows)) ||
        !dt_values("shared-probe", shared, sizeof(shared)) || cam[0] != 0x10000 ||
        cam[1] != 0x10000 || windows[0] != 0x02000000 || windows[1] != 0x02000000 ||
        windows[2] != 0xe0000000 || windows[3] != 0xff20000000ULL || shared[0] != 0x9fff0000 ||
        shared[1] !=
#if defined(PLB_PCI_SYSTEMOS)
            16384
#else
            8192
#endif
    ) {
        return false;
    }
    device->config = map_region(cam[0], cam[1]);
    if (!device->config) {
        return false;
    }
    unsigned blocks = 0, selected = 0;
    struct plb_vpci_caps chosen = {0};
    for (unsigned function = 0; function < 256; function++) {
        uint8_t snapshot[256];
        for (unsigned i = 0; i < sizeof(snapshot); i++) {
            snapshot[i] = device->config[function * 256 + i];
        }
        if (plb_le16(snapshot) != 0x1af4 ||
            (plb_le16(snapshot + 2) != 0x1042 && plb_le16(snapshot + 2) != 0x1001)) {
            continue;
        }
        blocks++;
        struct plb_vpci_caps caps;
        if (!plb_vpci_parse(snapshot, windows[0], windows[1], &caps) &&
            !plb_vpci_parse(snapshot, windows[2], windows[3], &caps)) {
            goto fail;
        }
        struct bridge_mappings mapped = {0};
        struct plb_pci_window regions[3] = {caps.common, caps.notify, caps.device};
        bool valid = true;
        for (unsigned i = 0; i < 3; i++) {
            mapped.regions[i] = map_region(regions[i].address, regions[i].bytes);
            mapped.sizes[i] = regions[i].bytes;
            if (!mapped.regions[i]) {
                valid = false;
            }
        }
        uint64_t sectors = 0;
        struct plb_vpci_io io = {&mapped, region_read, region_write, elapsed_ms, io_barrier};
        valid = valid && plb_vpci_capacity(&io, &sectors) && !mapped.invalid;
        receipt("candidate", function, sectors);
        if (valid && sectors == expected_bytes / 512 && selected == 0) {
            selected++;
            device->mappings = mapped;
            chosen = caps;
        } else {
            for (unsigned i = 0; i < 3; i++) {
                if (mapped.regions[i]) {
                    unmap_region(mapped.regions[i], mapped.sizes[i]);
                }
            }
            if (!valid || !allowed_capacity(sectors)) {
                goto fail;
            }
        }
    }
    if (blocks !=
#if defined(PLB_PCI_SYSTEMOS)
            3
#else
            2
#endif
        || selected != 1) {
        goto fail;
    }
    device->queue.io =
        (struct plb_vpci_io){&device->mappings, region_read, region_write, elapsed_ms, io_barrier};
    uint64_t dma = shared[0] + (uint64_t)role * 8192;
    device->queue.dma = map_region(dma, 8192);
    device->queue.dma_physical = dma;
    device->queue.dma_bytes = 8192;
    device->queue.notify_bytes = chosen.notify.bytes;
    device->queue.notify_multiplier = chosen.notify_multiplier;
    if (!device->queue.dma) {
        goto fail;
    }
    device->touched_queue = true;
    if (!plb_vpci_start(&device->queue) || device->mappings.invalid ||
        device->queue.capacity_sectors != expected_bytes / 512) {
        goto fail;
    }
    device->online = true;
    receipt(role == PLB_MEDIA_ROOT ? "queue_ready" : "system_queue_ready", dma, 8192);
    return true;
fail:
    (void)plb_media_device_close_for(role);
    return false;
}

bool plb_media_device_read_for(enum plb_media_role role, uint64_t offset,
                               uint8_t destination[4096]) {
    if (!role_valid(role)) {
        return false;
    }
    struct plb_media_slot *device = &devices[role];
    uint64_t image_bytes = role_bytes(role);
    if (!device->online || !destination || (offset & 4095) || offset >= image_bytes) {
        return false;
    }
    uint64_t remaining = image_bytes - offset;
    uint32_t bytes = remaining < 4096 ? (uint32_t)remaining : 4096;
    device->requests++;
    bool read = bytes == 4096 ? plb_vpci_read_page(&device->queue, offset / 512)
                              : plb_vpci_read(&device->queue, offset / 512, bytes);
    if (!read || device->mappings.invalid) {
        device->online = false;
        return false;
    }
    for (unsigned i = 0; i < 4096; i++) {
        destination[i] = i < bytes ? device->queue.dma[4096 + i] : 0;
    }
    return true;
}

uint64_t plb_media_device_requests_for(enum plb_media_role role) {
    return role_valid(role) ? devices[role].requests : 0;
}

bool plb_media_device_open(void) {
    return plb_media_device_open_for(PLB_MEDIA_ROOT);
}

bool plb_media_device_read(uint64_t offset, uint8_t destination[4096]) {
    return plb_media_device_read_for(PLB_MEDIA_ROOT, offset, destination);
}

bool plb_media_device_close(void) {
    return plb_media_device_close_for(PLB_MEDIA_ROOT);
}

uint64_t plb_media_device_requests(void) {
    return plb_media_device_requests_for(PLB_MEDIA_ROOT);
}

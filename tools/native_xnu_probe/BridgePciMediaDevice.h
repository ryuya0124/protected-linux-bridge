/* MIT. Each explicitly pinned diagnostic disk owns a separate queue and DMA
 * slice. The ordinary one-disk entry points remain for older probe profiles.
 */
#ifndef PLB_XNU_PCI_MEDIA_DEVICE_H
#define PLB_XNU_PCI_MEDIA_DEVICE_H
#include <stdbool.h>
#include <stdint.h>
#ifdef __cplusplus
extern "C" {
#endif
bool plb_media_device_open(void);
bool plb_media_device_read(uint64_t aligned_byte_offset, uint8_t destination[4096]);
bool plb_media_device_close(void);
uint64_t plb_media_device_requests(void);
enum plb_media_role {
    PLB_MEDIA_ROOT = 0,
    PLB_MEDIA_SYSTEM = 1,
};
bool plb_media_device_open_for(enum plb_media_role role);
bool plb_media_device_read_for(enum plb_media_role role, uint64_t aligned_byte_offset,
                               uint8_t destination[4096]);
bool plb_media_device_close_for(enum plb_media_role role);
uint64_t plb_media_device_requests_for(enum plb_media_role role);
#ifdef __cplusplus
}
#endif
#endif

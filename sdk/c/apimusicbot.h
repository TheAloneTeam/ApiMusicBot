#ifndef APIMUSICBOT_H
#define APIMUSICBOT_H

#ifdef __cplusplus
extern "C" {
#endif

typedef enum {
    AMB_OK = 0,
    AMB_ERR_INVALID_ARG = -1,
    AMB_ERR_RUNTIME = -2
} amb_status_t;

typedef struct {
    char *title;
    char *artist;
    char *platform;
    char *url;
} amb_track_t;

const char *amb_version(void);
amb_status_t amb_track_create(const char *title, const char *artist, const char *platform, const char *url, amb_track_t *out_track);
void amb_track_free(amb_track_t *track);

#ifdef __cplusplus
}
#endif

#endif /* APIMUSICBOT_H */

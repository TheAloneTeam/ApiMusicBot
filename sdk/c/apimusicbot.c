#include "apimusicbot.h"
#include <stdlib.h>
#include <string.h>

static char *amb_strdup(const char *s) {
    if (!s) return NULL;
    size_t len = strlen(s) + 1;
    char *copy = (char *)malloc(len);
    if (copy) memcpy(copy, s, len);
    return copy;
}

const char *amb_version(void) {
    return "0.1.0";
}

amb_status_t amb_track_create(const char *title, const char *artist, const char *platform, const char *url, amb_track_t *out_track) {
    if (!title || !url || !out_track) return AMB_ERR_INVALID_ARG;
    out_track->title = amb_strdup(title);
    out_track->artist = amb_strdup(artist ? artist : "Unknown");
    out_track->platform = amb_strdup(platform ? platform : "unknown");
    out_track->url = amb_strdup(url);
    if (!out_track->title || !out_track->url) {
        amb_track_free(out_track);
        return AMB_ERR_RUNTIME;
    }
    return AMB_OK;
}

void amb_track_free(amb_track_t *track) {
    if (!track) return;
    free(track->title);
    free(track->artist);
    free(track->platform);
    free(track->url);
    track->title = NULL;
    track->artist = NULL;
    track->platform = NULL;
    track->url = NULL;
}

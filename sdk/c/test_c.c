#include "apimusicbot.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>

int main(void) {
    assert(strcmp(amb_version(), "0.1.0") == 0);

    amb_track_t track;
    amb_status_t st = amb_track_create("Blinding Lights", "The Weeknd", "youtube", "https://youtu.be/4NRXx6U8ABQ", &track);
    assert(st == AMB_OK);
    assert(strcmp(track.title, "Blinding Lights") == 0);
    assert(strcmp(track.artist, "The Weeknd") == 0);
    assert(strcmp(track.platform, "youtube") == 0);
    amb_track_free(&track);
    assert(track.title == NULL);

    assert(amb_track_create(NULL, NULL, NULL, NULL, &track) == AMB_ERR_INVALID_ARG);
    printf("C SDK tests passed!\n");
    return 0;
}

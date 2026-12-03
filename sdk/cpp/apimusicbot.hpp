#pragma once

#include "../c/apimusicbot.h"
#include <stdexcept>
#include <string>

namespace apimusicbot {

class Track {
public:
    Track(const std::string &title,
          const std::string &artist,
          const std::string &platform,
          const std::string &url) {
        if (amb_track_create(title.c_str(), artist.c_str(), platform.c_str(), url.c_str(), &raw_) != AMB_OK) {
            throw std::runtime_error("Failed to create APIMusicBot track");
        }
    }

    ~Track() { amb_track_free(&raw_); }

    Track(const Track &) = delete;
    Track &operator=(const Track &) = delete;

    std::string title() const { return raw_.title ? raw_.title : ""; }
    std::string artist() const { return raw_.artist ? raw_.artist : ""; }
    std::string platform() const { return raw_.platform ? raw_.platform : ""; }
    std::string url() const { return raw_.url ? raw_.url : ""; }

private:
    amb_track_t raw_{};
};

inline std::string version() {
    return amb_version();
}

} // namespace apimusicbot

#include "apimusicbot.hpp"
#include <cassert>
#include <iostream>

int main() {
    assert(apimusicbot::version() == "0.1.0");
    apimusicbot::Track track("Blinding Lights", "The Weeknd", "youtube", "https://youtu.be/4NRXx6U8ABQ");
    assert(track.title() == "Blinding Lights");
    assert(track.artist() == "The Weeknd");
    assert(track.platform() == "youtube");
    std::cout << "C++ SDK tests passed!" << std::endl;
    return 0;
}

# Versioned KCS releases behind rt_audio::kcs (include <rt_audio/kcs.hpp>), on Project 3.
# The 16 kHz core is KCS's own C++ (kcs-*/upstream/cpp/, compiled as is); the Python
# reference under kcs-*/upstream/scripts/ is not compiled.
add_library(rt_audio_kcs STATIC
  registry.cpp
  kcs-f01-b3af86817/pipeline.cpp
  kcs-f01-b3af86817/processor.cpp
  kcs-f01-b3af86817/upstream/cpp/core.cpp)
add_library(rt_audio::kcs ALIAS rt_audio_kcs)
target_include_directories(rt_audio_kcs PUBLIC "${CMAKE_CURRENT_SOURCE_DIR}/include")
target_link_libraries(rt_audio_kcs PUBLIC rt_audio::project3)
target_compile_options(rt_audio_kcs PRIVATE -Wall -Wextra -Wpedantic -Werror)

add_executable(kcs_f01_equiv kcs-f01-b3af86817/equiv_main.cpp kcs-f01-b3af86817/pipeline.cpp
  kcs-f01-b3af86817/upstream/cpp/core.cpp)
target_compile_features(kcs_f01_equiv PRIVATE cxx_std_20)
target_compile_options(kcs_f01_equiv PRIVATE -Wall -Wextra -Wpedantic -Werror)

if(BUILD_TESTING)
  add_executable(kcs_tests tests/kcs_tests.cpp)
  target_link_libraries(kcs_tests PRIVATE rt_audio::kcs)
  target_compile_options(kcs_tests PRIVATE -Wall -Wextra -Wpedantic -Werror)
  add_test(NAME kcs_tests COMMAND kcs_tests)
  set_tests_properties(kcs_tests PROPERTIES TIMEOUT 60)
endif()

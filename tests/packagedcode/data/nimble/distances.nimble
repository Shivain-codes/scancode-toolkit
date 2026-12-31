# Package

version       = "0.2.0"
author        = "ayman albaz"
description   = "Distances is a high performance Nim library for calculating distances."
license       = "Apache-2.0"
srcDir        = "src"
bin           = @["distances"]
installExt    = @["nim"]
skipDirs      = @["tests"]

# Dependencies

requires "nim >= 1.4.6"
requires "jester >= 0.5.0", "db_connector"
requires "https://github.com/example/helper#0.1.0"

task test, "Run the test suite":
  exec "nim c -r tests/tester"

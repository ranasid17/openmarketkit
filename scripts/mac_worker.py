"""Frozen Mac entry point for the native service and its isolated ZIP decoder."""
import os
import sys


def main():
    # safe_bundle re-enters sys.executable. Never open a library in that child.
    if sys.argv[1:] == ["-m", "drift_data.option_import"]:
        from drift_data.option_export import MAX_BYTES
        from drift_data.option_import import _bundle
        from drift_data.storage.store import canonical
        sys.stdout.buffer.write(canonical(_bundle(sys.stdin.buffer.read(MAX_BYTES + 1))))
        return 0
    if sys.argv[1:]:
        raise SystemExit("Unknown worker mode")

    import certifi
    os.environ["SSL_CERT_FILE"] = certifi.where()
    from ui import native
    return native.main()


if __name__ == "__main__":
    raise SystemExit(main())

"""Standalone pyttsx3 smoke check."""


def main() -> int:
    engine = None
    try:
        import pyttsx3

        engine = pyttsx3.init()
        engine.setProperty("rate", 150)
        engine.say("Hello! I am Vision Scribe. I can help you identify objects around you.")
        engine.runAndWait()
        return 0
    except Exception as error:
        print(f"Speech test failed: {error}")
        return 1
    finally:
        if engine is not None:
            try:
                engine.stop()
            except Exception as error:
                print(f"Speech cleanup warning: {error}")


if __name__ == "__main__":
    raise SystemExit(main())

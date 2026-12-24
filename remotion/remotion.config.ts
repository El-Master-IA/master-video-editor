import { Config } from "@remotion/cli/config";

// La concurrencia entre renders la controla api/remotion_service.py (comparte CPU con Whisper y FFmpeg).
Config.setVideoImageFormat("jpeg");
Config.setOverwriteOutput(true);

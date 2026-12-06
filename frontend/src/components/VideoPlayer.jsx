import { forwardRef, useEffect, useImperativeHandle, useRef } from "react";

let apiPromise = null;

/** Load the YouTube IFrame API script once and resolve with window.YT. */
function loadYouTubeApi() {
  if (window.YT?.Player) return Promise.resolve(window.YT);
  if (!apiPromise) {
    apiPromise = new Promise((resolve) => {
      const previous = window.onYouTubeIframeAPIReady;
      window.onYouTubeIframeAPIReady = () => {
        previous?.();
        resolve(window.YT);
      };
      const script = document.createElement("script");
      script.src = "https://www.youtube.com/iframe_api";
      document.head.appendChild(script);
    });
  }
  return apiPromise;
}

/**
 * Embedded YouTube player. Parents call ref.current.seekTo(seconds).
 * A seek requested before the player is ready is applied once it is.
 */
const VideoPlayer = forwardRef(function VideoPlayer({ videoId }, ref) {
  const containerRef = useRef(null);
  const playerRef = useRef(null);
  const readyRef = useRef(false);
  const pendingSeekRef = useRef(null);

  useEffect(() => {
    let cancelled = false;
    // YT.Player replaces the element it is given, so give it a node React doesn't manage
    const host = document.createElement("div");
    containerRef.current.appendChild(host);

    loadYouTubeApi().then((YT) => {
      if (cancelled) return;
      playerRef.current = new YT.Player(host, {
        videoId,
        width: "100%",
        height: "100%",
        playerVars: { rel: 0, modestbranding: 1, playsinline: 1 },
        events: {
          onReady: () => {
            readyRef.current = true;
            if (pendingSeekRef.current !== null) {
              playerRef.current.seekTo(pendingSeekRef.current, true);
              playerRef.current.playVideo();
              pendingSeekRef.current = null;
            }
          },
        },
      });
    });

    const container = containerRef.current;
    return () => {
      cancelled = true;
      readyRef.current = false;
      playerRef.current?.destroy();
      playerRef.current = null;
      container.replaceChildren();
    };
  }, [videoId]);

  useImperativeHandle(ref, () => ({
    seekTo(seconds) {
      if (readyRef.current && playerRef.current) {
        playerRef.current.seekTo(seconds, true);
        playerRef.current.playVideo();
      } else {
        pendingSeekRef.current = seconds;
      }
    },
  }));

  return (
    <div className="relative aspect-video w-full overflow-hidden rounded-xl bg-slate-900 shadow-lg ring-1 ring-slate-900/10">
      <div ref={containerRef} className="absolute inset-0 [&>iframe]:h-full [&>iframe]:w-full" />
    </div>
  );
});

export default VideoPlayer;

import { ImageResponse } from "next/og"

export const size = { width: 180, height: 180 }
export const contentType = "image/png"

/** Compact NAU monogram using the verified navy and gold brand palette. */
export default function AppleIcon() {
  return new ImageResponse(
    <div
      style={{
        width: "100%",
        height: "100%",
        display: "flex",
        alignItems: "center",
        justifyContent: "center",
        position: "relative",
        background: "#004883",
        color: "white",
        fontFamily: "Arial, sans-serif",
        fontSize: 112,
        fontWeight: 800,
      }}
    >
      N
      <div
        style={{
          position: "absolute",
          bottom: 28,
          left: 34,
          right: 34,
          height: 12,
          borderRadius: 12,
          background: "#c49227",
        }}
      />
    </div>,
    size
  )
}

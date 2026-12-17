import zpsIcon from "@/assets/brand/zps-icon.png";
import zpsIconWhite from "@/assets/brand/zps-icon-white.png";
import zpsMark from "@/assets/brand/zps-mark.png";
import zpsMarkWhite from "@/assets/brand/zps-mark-white.png";

/** Tên hiển thị của hệ thống - dùng chung cho mọi nơi trong giao diện. */
export const APP_NAME = "ZPS VOICE TTS";
export const BRAND_TAGLINE = "From Zero To Possibilities.";

interface BrandImageProps {
  className?: string;
}

/**
 * Logo Mark ZPS (3 hexagon). Bản màu trên nền sáng, bản trắng ở chế độ tối -
 * Brand Book v1.2 mục 35: không đặt logo màu lên nền không phải trắng/Cloud.
 */
export const ZpsMark = ({ className = "" }: BrandImageProps) => (
  <span className={`studio-logo ${className}`}>
    <img
      alt="ZPS"
      className="studio-logo-light"
      draggable={false}
      height={96}
      src={zpsMark}
      width={275}
    />
    <img
      alt="ZPS"
      className="studio-logo-dark"
      draggable={false}
      height={96}
      src={zpsMarkWhite}
      width={275}
    />
  </span>
);

/** Icon Mark ZPS (hexagon Z) - dùng khi không gian hẹp (Brand Book mục 31). */
export const ZpsIcon = ({ className = "" }: BrandImageProps) => (
  <span className={`studio-logo ${className}`}>
    <img
      alt="ZPS"
      className="studio-logo-light"
      draggable={false}
      height={160}
      src={zpsIcon}
      width={160}
    />
    <img
      alt="ZPS"
      className="studio-logo-dark"
      draggable={false}
      height={160}
      src={zpsIconWhite}
      width={160}
    />
  </span>
);

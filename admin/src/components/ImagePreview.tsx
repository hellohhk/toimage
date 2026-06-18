import { Image } from 'antd';

interface ImagePreviewProps {
  src?: string | null;
  alt?: string;
  width?: number;
  height?: number;
}

export default function ImagePreview({ src, alt = '图片预览', width = 72, height = 72 }: ImagePreviewProps) {
  if (!src) {
    return <div className="image-preview-placeholder">暂无图片</div>;
  }

  return (
    <Image
      src={src}
      alt={alt}
      width={width}
      height={height}
      className="image-preview"
      preview={{ mask: '预览' }}
    />
  );
}
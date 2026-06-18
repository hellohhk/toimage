import { Card, Space, Typography, type CardProps } from 'antd';
import type { ReactNode } from 'react';

interface PageContainerProps {
  title: string;
  description?: string;
  extra?: ReactNode;
  children: ReactNode;
  cardProps?: CardProps;
}

export default function PageContainer({
  title,
  description,
  extra,
  children,
  cardProps,
}: PageContainerProps) {
  return (
    <Space direction="vertical" size={16} className="page-container">
      <div className="page-header">
        <div>
          <Typography.Title level={3} className="page-title">
            {title}
          </Typography.Title>
          {description ? <Typography.Text type="secondary">{description}</Typography.Text> : null}
        </div>
        {extra ? <div className="page-extra">{extra}</div> : null}
      </div>
      <Card className="page-card" {...cardProps}>
        {children}
      </Card>
    </Space>
  );
}
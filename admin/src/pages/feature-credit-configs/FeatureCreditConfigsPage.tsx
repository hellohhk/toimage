import { Button, InputNumber, Space, Switch, Table, Tag, Typography, message, type TableProps } from 'antd';
import { useCallback, useEffect, useMemo, useState } from 'react';
import PageContainer from '../../components/PageContainer';
import Permission from '../../components/Permission';
import { isApiErrorHandled } from '../../services/api';
import {
  featureCreditConfigsService,
  type FeatureCreditConfigPayload,
} from '../../services/featureCreditConfigs';

type EditableFeatureConfig = FeatureCreditConfigPayload & {
  draftCreditCost: number;
  draftEnabled: boolean;
};

const toEditable = (item: FeatureCreditConfigPayload): EditableFeatureConfig => ({
  ...item,
  draftCreditCost: item.creditCost,
  draftEnabled: item.enabled,
});

export default function FeatureCreditConfigsPage() {
  const [items, setItems] = useState<EditableFeatureConfig[]>([]);
  const [loading, setLoading] = useState(false);
  const [savingKey, setSavingKey] = useState<string | null>(null);

  const loadConfigs = useCallback(async () => {
    setLoading(true);
    try {
      const result = await featureCreditConfigsService.list();
      setItems(result.map(toEditable));
    } catch (error) {
      if (!isApiErrorHandled(error)) {
        message.error(error instanceof Error ? error.message : '积分消耗配置加载失败');
      }
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    queueMicrotask(() => {
      void loadConfigs();
    });
  }, [loadConfigs]);

  const updateDraft = useCallback((featureKey: string, patch: Partial<EditableFeatureConfig>) => {
    setItems((current) =>
      current.map((item) => (item.featureKey === featureKey ? { ...item, ...patch } : item)),
    );
  }, []);

  const saveRow = useCallback(async (record: EditableFeatureConfig) => {
    setSavingKey(record.featureKey);
    try {
      const updated = await featureCreditConfigsService.update(record.featureKey, {
        creditCost: record.draftCreditCost,
        enabled: record.draftEnabled,
      });
      setItems((current) =>
        current.map((item) => (item.featureKey === record.featureKey ? toEditable(updated) : item)),
      );
      message.success('积分消耗配置已保存');
    } catch (error) {
      if (!isApiErrorHandled(error)) {
        message.error(error instanceof Error ? error.message : '积分消耗配置保存失败');
      }
    } finally {
      setSavingKey(null);
    }
  }, []);

  const columns = useMemo<TableProps<EditableFeatureConfig>['columns']>(
    () => [
      {
        title: '功能名称',
        dataIndex: 'featureName',
        width: 180,
        render: (value: string) => <Typography.Text strong>{value}</Typography.Text>,
      },
      {
        title: '功能标识 key',
        dataIndex: 'featureKey',
        width: 220,
        render: (value: string) => <Typography.Text code>{value}</Typography.Text>,
      },
      {
        title: '每次消耗积分',
        dataIndex: 'draftCreditCost',
        width: 180,
        render: (_value: number, record) => (
          <InputNumber
            min={0}
            precision={0}
            value={record.draftCreditCost}
            onChange={(value) => updateDraft(record.featureKey, { draftCreditCost: Math.max(0, Number(value ?? 0)) })}
          />
        ),
      },
      {
        title: '状态',
        dataIndex: 'draftEnabled',
        width: 160,
        render: (_value: boolean, record) => (
          <Space>
            <Switch
              checked={record.draftEnabled}
              checkedChildren="启用"
              unCheckedChildren="禁用"
              onChange={(checked) => updateDraft(record.featureKey, { draftEnabled: checked })}
            />
            {record.draftEnabled ? <Tag color="green">启用</Tag> : <Tag>禁用</Tag>}
          </Space>
        ),
      },
      {
        title: '操作',
        key: 'actions',
        width: 140,
        render: (_value: unknown, record) => (
          <Permission permission="configs:update">
            <Button
              type="primary"
              size="small"
              loading={savingKey === record.featureKey}
              onClick={() => void saveRow(record)}
            >
              保存
            </Button>
          </Permission>
        ),
      },
    ],
    [saveRow, savingKey, updateDraft],
  );

  return (
    <PageContainer
      title="积分消耗设置"
      description="配置各生图功能每次使用的积分消耗和启用状态。"
      extra={<Button onClick={() => void loadConfigs()}>刷新</Button>}
    >
      <Table
        rowKey="featureKey"
        loading={loading}
        columns={columns}
        dataSource={items}
        pagination={false}
      />
    </PageContainer>
  );
}

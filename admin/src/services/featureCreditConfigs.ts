import { request } from './api';

export interface FeatureCreditConfigPayload {
  featureKey: string;
  featureName: string;
  creditCost: number;
  enabled: boolean;
  sortOrder: number;
}

export interface FeatureCreditConfigUpdatePayload {
  creditCost: number;
  enabled: boolean;
}

export const featureCreditConfigsService = {
  list: () => request<FeatureCreditConfigPayload[]>({ method: 'GET', url: '/feature-credit-configs' }),
  update: (featureKey: string, data: FeatureCreditConfigUpdatePayload) =>
    request<FeatureCreditConfigPayload>({
      method: 'PUT',
      url: `/feature-credit-configs/${featureKey}`,
      data,
    }),
};

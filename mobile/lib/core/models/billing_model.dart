import 'package:equatable/equatable.dart';

String _formatPrice(dynamic cents, dynamic currency) {
  final amount = cents is num ? cents / 100 : 0;
  final code = currency?.toString() ?? 'USD';
  return '$code ${amount.toStringAsFixed(2)}';
}

/// A purchasable credit pack.
class CreditProduct extends Equatable {
  final String id;
  final String name;
  final String description;
  final int credits;
  final double price;
  final String priceLabel;
  final bool isPopular;
  final bool isAvailable;

  const CreditProduct({
    required this.id,
    required this.name,
    required this.description,
    required this.credits,
    required this.price,
    required this.priceLabel,
    this.isPopular = false,
    this.isAvailable = true,
  });

  factory CreditProduct.fromJson(Map<String, dynamic> json) {
    return CreditProduct(
      id: json['product_id']?.toString() ?? json['id']?.toString() ?? '',
      name: json['name']?.toString() ?? '',
      description: json['description']?.toString() ?? '',
      credits: json['credits'] as int? ?? json['credit'] as int? ?? 0,
      price: ((json['price'] as num?)?.toDouble()) ??
          (((json['price_cents']) as num?)?.toDouble() ?? 0) / 100,
      priceLabel: json['price_label']?.toString() ??
          json['priceLabel']?.toString() ??
          _formatPrice(json['price_cents'], json['currency']),
      isPopular: json['is_popular'] == true || json['isPopular'] == true,
      isAvailable:
          json['is_available'] != false && json['isAvailable'] != false,
    );
  }

  @override
  List<Object?> get props => [
        id,
        name,
        description,
        credits,
        price,
        priceLabel,
        isPopular,
        isAvailable
      ];
}

/// A subscription plan.
class SubscriptionPlan extends Equatable {
  final String id;
  final String name;
  final String description;
  final double monthlyPrice;
  final String priceLabel;
  final int monthlyCredits;
  final List<String> features;
  final bool isPopular;
  final bool isAvailable;

  const SubscriptionPlan({
    required this.id,
    required this.name,
    required this.description,
    required this.monthlyPrice,
    required this.priceLabel,
    required this.monthlyCredits,
    this.features = const [],
    this.isPopular = false,
    this.isAvailable = true,
  });

  factory SubscriptionPlan.fromJson(Map<String, dynamic> json) {
    return SubscriptionPlan(
      id: json['product_id']?.toString() ?? json['id']?.toString() ?? '',
      name: json['name']?.toString() ?? '',
      description: json['description']?.toString() ?? '',
      monthlyPrice: ((json['monthly_price'] as num?)?.toDouble()) ??
          (((json['price_cents']) as num?)?.toDouble() ?? 0) / 100,
      priceLabel: json['price_label']?.toString() ??
          json['priceLabel']?.toString() ??
          _formatPrice(json['price_cents'], json['currency']),
      monthlyCredits: json['monthly_credits'] as int? ??
          json['monthlyCredits'] as int? ??
          json['monthly_quota'] as int? ??
          0,
      features: (json['features'] as List<dynamic>?)
              ?.map((e) => e.toString())
              .toList() ??
          [],
      isPopular: json['is_popular'] == true || json['isPopular'] == true,
      isAvailable:
          json['is_available'] != false && json['isAvailable'] != false,
    );
  }

  @override
  List<Object?> get props => [
        id,
        name,
        description,
        monthlyPrice,
        priceLabel,
        monthlyCredits,
        features,
        isPopular,
        isAvailable
      ];
}

/// A credit transaction record.
class CreditTransaction extends Equatable {
  final String id;
  final int delta; // positive = credit, negative = debit
  final int balanceAfter;
  final String? description;
  final String type; // 'purchase', 'subscription', 'usage', 'refund', 'bonus'
  final DateTime createdAt;

  const CreditTransaction({
    required this.id,
    required this.delta,
    required this.balanceAfter,
    this.description,
    required this.type,
    required this.createdAt,
  });

  factory CreditTransaction.fromJson(Map<String, dynamic> json) {
    return CreditTransaction(
      id: json['id']?.toString() ?? '',
      delta: json['delta'] as int? ?? 0,
      balanceAfter:
          json['balance_after'] as int? ?? json['balanceAfter'] as int? ?? 0,
      description: json['description']?.toString(),
      type: json['type']?.toString() ?? '',
      createdAt: DateTime.tryParse(json['created_at']?.toString() ?? '') ??
          DateTime.now(),
    );
  }

  bool get isCredit => delta > 0;
  bool get isDebit => delta < 0;

  @override
  List<Object?> get props =>
      [id, delta, balanceAfter, description, type, createdAt];
}

class ZpayOrder extends Equatable {
  final String orderId;
  final String outTradeNo;
  final String payUrl;
  final String paymentMode;
  final String? qrCodeUrl;

  const ZpayOrder({
    required this.orderId,
    required this.outTradeNo,
    required this.payUrl,
    this.paymentMode = 'page',
    this.qrCodeUrl,
  });

  factory ZpayOrder.fromJson(Map<String, dynamic> json) {
    return ZpayOrder(
      orderId: json['order_id']?.toString() ?? '',
      outTradeNo: json['out_trade_no']?.toString() ?? '',
      payUrl: json['pay_url']?.toString() ?? '',
      paymentMode: json['payment_mode']?.toString() ?? 'page',
      qrCodeUrl: json['qr_code_url']?.toString(),
    );
  }

  @override
  List<Object?> get props =>
      [orderId, outTradeNo, payUrl, paymentMode, qrCodeUrl];
}

class BillingOrderStatus extends Equatable {
  final String orderId;
  final String? outTradeNo;
  final String provider;
  final String productId;
  final String status;
  final int? amountCents;
  final String? currency;
  final DateTime? paidAt;
  final DateTime? createdAt;

  const BillingOrderStatus({
    required this.orderId,
    this.outTradeNo,
    required this.provider,
    required this.productId,
    required this.status,
    this.amountCents,
    this.currency,
    this.paidAt,
    this.createdAt,
  });

  factory BillingOrderStatus.fromJson(Map<String, dynamic> json) {
    return BillingOrderStatus(
      orderId: json['order_id']?.toString() ?? '',
      outTradeNo: json['out_trade_no']?.toString(),
      provider: json['provider']?.toString() ?? '',
      productId: json['product_id']?.toString() ?? '',
      status: json['status']?.toString() ?? '',
      amountCents: json['amount_cents'] as int?,
      currency: json['currency']?.toString(),
      paidAt: DateTime.tryParse(json['paid_at']?.toString() ?? ''),
      createdAt: DateTime.tryParse(json['created_at']?.toString() ?? ''),
    );
  }

  bool get isPaid => status == 'paid';

  @override
  List<Object?> get props => [
        orderId,
        outTradeNo,
        provider,
        productId,
        status,
        amountCents,
        currency,
        paidAt,
        createdAt,
      ];
}

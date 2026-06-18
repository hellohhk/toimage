import 'package:flutter/material.dart';
import '../../shared/widgets/common_widgets.dart';

class HistoryScreen extends StatelessWidget {
  const HistoryScreen({super.key});

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('History')),
      body: const AppEmptyView(
        title: 'No generation history yet',
        subtitle: 'Your created images will appear here',
        icon: Icons.history,
      ),
    );
  }
}

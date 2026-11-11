import 'package:flutter/material.dart';

import '../models/config.dart';
import 'navigation.dart';
import 'widgets.dart';

class SearchPage extends StatefulWidget {
  const SearchPage({super.key, required this.config, required this.scope});

  final LibraryConfig config;
  final Album scope;

  @override
  State<SearchPage> createState() => _SearchPageState();
}

class _SearchPageState extends State<SearchPage> {
  final TextEditingController _controller = TextEditingController();
  String _query = '';

  @override
  void dispose() {
    _controller.dispose();
    super.dispose();
  }

  List<PlayItem> get _results {
    final keyword = _query.trim().toLowerCase();
    if (keyword.isEmpty) return const [];
    return widget.scope
        .flatten(order: widget.config.playback.order)
        .where((item) =>
            item.displayTitle.toLowerCase().contains(keyword) ||
            item.title.toLowerCase().contains(keyword) ||
            (item.upName ?? '').toLowerCase().contains(keyword) ||
            (item.bvid ?? '').toLowerCase().contains(keyword))
        .toList(growable: false);
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final results = _results;
    return Scaffold(
      appBar: AppBar(
        title: TextField(
          controller: _controller,
          autofocus: true,
          textInputAction: TextInputAction.search,
          decoration: const InputDecoration(
            hintText: '搜索标题、UP 主或 BV 号',
            border: InputBorder.none,
          ),
          onChanged: (value) => setState(() => _query = value),
        ),
        actions: [
          if (_query.isNotEmpty)
            IconButton(
              tooltip: '清空',
              icon: const Icon(Icons.close),
              onPressed: () {
                _controller.clear();
                setState(() => _query = '');
              },
            ),
        ],
      ),
      body: _query.trim().isEmpty
          ? EmptyState(message: '输入关键词，搜索「${widget.scope.displayTitle}」目录下的内容', icon: Icons.search)
          : results.isEmpty
              ? const EmptyState(message: '没有匹配的内容', icon: Icons.search_off)
              : ListView.builder(
                  padding: const EdgeInsets.fromLTRB(16, 8, 16, 24),
                  itemCount: results.length + 1,
                  itemBuilder: (context, index) {
                    if (index == 0) {
                      return Padding(
                        padding: const EdgeInsets.only(bottom: 8),
                        child: Text(
                          '找到 ${results.length} 个',
                          style: theme.textTheme.bodySmall?.copyWith(
                            color: theme.colorScheme.onSurfaceVariant,
                          ),
                        ),
                      );
                    }
                    final item = results[index - 1];
                    return ItemTile(
                      item: item,
                      showUpName: widget.config.features.showUpName,
                      showDuration: widget.config.features.showDuration,
                      onTap: () => openPlayer(
                        context,
                        config: widget.config,
                        scope: widget.scope,
                        item: item,
                      ),
                    );
                  },
                ),
    );
  }
}

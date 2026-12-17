# 肯定句 API：集合与批量接口配置

## 公开集合数据库连接

在服务器的 `/home/container/envs/afst-spell-api.env` 中配置 SurrealDB 连接信息。`DB_URL`、`DB_USER` 和 `DB_PASSWORD` 应使用同一服务器上 `encrypted-chat` 项目正在使用的实际值：

```dotenv
DB_URL=http://127.0.0.1:8010
DB_USER=root
DB_PASSWORD=替换为现有 SurrealDB 密码
COLLECTIONS_TOKEN=单独生成的管理 Token
```

上面列出的 DB_URL 和 DB_USER 是代码默认示例；以现有服务器的有效配置为准。不要把真实密码或管理 Token 提交到仓库。

管理 Token 可单独生成，例如：

```bash
openssl rand -hex 32
```

集合数据默认写入独立的 SurrealDB 空间：

- Namespace：`afsp`
- Database：`public_collections`

可以通过 `COLLECTIONS_DB_NAMESPACE` 和 `COLLECTIONS_DB_DATABASE` 覆盖。该空间与 encrypted-chat 使用的数据库分开，不需要调用 Store API。

修改环境文件后，需要重新加载/重启 `afst-spell-api` Python 服务。

## 集合 API

公开读取，不需要 Token：

- `GET /collections`：集合目录（不返回 UID 明细）
- `GET /collections/{collection_id}`：集合详情及 UID 列表

管理操作需要请求头 `Authorization: Bearer <COLLECTIONS_TOKEN>`：

- `POST /collections`：创建集合
- `PUT /collections/{collection_id}`：更新集合
- `DELETE /collections/{collection_id}`：删除集合

创建和更新的 JSON 请求体：

```json
{
  "name": "睡前放松",
  "description": "睡前使用的肯定句",
  "uid_list": ["完整 UID"]
}
```

## 批量 UID 接口

新增 POST JSON 入口，旧 GET 入口继续保留兼容：

- `POST /get_list_by_uid_list`
- `POST /get_spell_by_uid_list`

请求体示例：

```json
{
  "uid_list": ["完整 UID"],
  "lang": "cn"
}
```

应用代码没有为 UID 数量或请求体大小另设固定上限；实际传输仍受服务器、反向代理及运行环境本身的限制。
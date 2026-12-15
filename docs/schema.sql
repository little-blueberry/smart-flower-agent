
/*!40101 SET @OLD_CHARACTER_SET_CLIENT=@@CHARACTER_SET_CLIENT */;
/*!40101 SET @OLD_CHARACTER_SET_RESULTS=@@CHARACTER_SET_RESULTS */;
/*!40101 SET @OLD_COLLATION_CONNECTION=@@COLLATION_CONNECTION */;
/*!50503 SET NAMES utf8mb4 */;
/*!40103 SET @OLD_TIME_ZONE=@@TIME_ZONE */;
/*!40103 SET TIME_ZONE='+00:00' */;
/*!40014 SET @OLD_UNIQUE_CHECKS=@@UNIQUE_CHECKS, UNIQUE_CHECKS=0 */;
/*!40014 SET @OLD_FOREIGN_KEY_CHECKS=@@FOREIGN_KEY_CHECKS, FOREIGN_KEY_CHECKS=0 */;
/*!40101 SET @OLD_SQL_MODE=@@SQL_MODE, SQL_MODE='NO_AUTO_VALUE_ON_ZERO' */;
/*!40111 SET @OLD_SQL_NOTES=@@SQL_NOTES, SQL_NOTES=0 */;
DROP TABLE IF EXISTS `chat_messages`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `chat_messages` (
  `id` bigint NOT NULL AUTO_INCREMENT,
  `session_id` bigint NOT NULL,
  `user_id` bigint DEFAULT NULL,
  `role` varchar(20) NOT NULL COMMENT 'user/assistant/system/tool',
  `content` text,
  `content_type` varchar(20) NOT NULL DEFAULT 'text',
  `image_urls` json DEFAULT NULL,
  `intent` varchar(30) DEFAULT NULL,
  `references_json` json DEFAULT NULL,
  `followup_json` json DEFAULT NULL,
  `model_name` varchar(64) DEFAULT NULL,
  `prompt_tokens` int DEFAULT NULL,
  `completion_tokens` int DEFAULT NULL,
  `latency_ms` int DEFAULT NULL,
  `is_error` tinyint(1) NOT NULL DEFAULT '0',
  `status` int NOT NULL DEFAULT '1',
  `created_at` datetime NOT NULL DEFAULT (now()),
  `updated_at` datetime NOT NULL DEFAULT (now()),
  PRIMARY KEY (`id`),
  KEY `idx_messages_session_id` (`session_id`,`id`),
  KEY `idx_messages_user_time` (`user_id`,`created_at`),
  CONSTRAINT `chat_messages_ibfk_1` FOREIGN KEY (`session_id`) REFERENCES `chat_sessions` (`id`) ON DELETE CASCADE
) ENGINE=InnoDB AUTO_INCREMENT=141 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci COMMENT='聊天消息表';
/*!40101 SET character_set_client = @saved_cs_client */;
DROP TABLE IF EXISTS `chat_sessions`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `chat_sessions` (
  `id` bigint NOT NULL AUTO_INCREMENT,
  `session_uuid` char(32) NOT NULL,
  `user_id` bigint NOT NULL,
  `title` varchar(100) DEFAULT NULL,
  `session_type` varchar(20) NOT NULL DEFAULT 'chat',
  `env_profile` json DEFAULT NULL COMMENT '环境画像',
  `env_asked` json DEFAULT NULL COMMENT '已追问字段',
  `context_summary` text COMMENT '滚动摘要',
  `message_count` int NOT NULL DEFAULT '0',
  `last_message_at` datetime DEFAULT NULL,
  `is_pinned` tinyint(1) NOT NULL DEFAULT '0',
  `status` int NOT NULL DEFAULT '1',
  `created_at` datetime NOT NULL DEFAULT (now()),
  `updated_at` datetime NOT NULL DEFAULT (now()),
  PRIMARY KEY (`id`),
  UNIQUE KEY `session_uuid` (`session_uuid`),
  KEY `idx_sessions_user_time` (`user_id`,`status`,`last_message_at`),
  CONSTRAINT `chat_sessions_ibfk_1` FOREIGN KEY (`user_id`) REFERENCES `users` (`id`) ON DELETE RESTRICT
) ENGINE=InnoDB AUTO_INCREMENT=38 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci COMMENT='聊天会话表';
/*!40101 SET character_set_client = @saved_cs_client */;
DROP TABLE IF EXISTS `diagnosis_records`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `diagnosis_records` (
  `id` bigint NOT NULL AUTO_INCREMENT,
  `user_id` bigint NOT NULL,
  `session_id` bigint DEFAULT NULL,
  `plant_id` bigint DEFAULT NULL,
  `plant_name_raw` varchar(100) DEFAULT NULL,
  `image_url` varchar(500) NOT NULL,
  `symptom_tags` json DEFAULT NULL,
  `diagnosis_type` varchar(30) DEFAULT NULL,
  `severity` int DEFAULT NULL,
  `confidence` decimal(3,2) DEFAULT NULL,
  `conclusion` text,
  `suggestions` json DEFAULT NULL,
  `raw_ai_response` json DEFAULT NULL,
  `model_name` varchar(64) DEFAULT NULL,
  `latency_ms` int DEFAULT NULL,
  `feedback` smallint DEFAULT NULL COMMENT '1有帮助 -1不准',
  `status` int NOT NULL DEFAULT '1',
  `created_at` datetime NOT NULL DEFAULT (now()),
  `updated_at` datetime NOT NULL DEFAULT (now()),
  PRIMARY KEY (`id`),
  KEY `idx_diag_plant` (`plant_id`,`created_at`),
  KEY `idx_diag_type` (`diagnosis_type`,`severity`),
  KEY `idx_diag_user_time` (`user_id`,`created_at`),
  CONSTRAINT `diagnosis_records_ibfk_1` FOREIGN KEY (`user_id`) REFERENCES `users` (`id`) ON DELETE RESTRICT,
  CONSTRAINT `diagnosis_records_ibfk_2` FOREIGN KEY (`plant_id`) REFERENCES `plants` (`id`) ON DELETE SET NULL
) ENGINE=InnoDB AUTO_INCREMENT=2 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci COMMENT='诊断记录表';
/*!40101 SET character_set_client = @saved_cs_client */;
DROP TABLE IF EXISTS `plant_categories`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `plant_categories` (
  `id` bigint NOT NULL AUTO_INCREMENT,
  `name` varchar(50) NOT NULL COMMENT '分类名',
  `slug` varchar(50) NOT NULL COMMENT '英文标识',
  `parent_id` bigint DEFAULT NULL,
  `icon` varchar(255) DEFAULT NULL,
  `description` varchar(255) DEFAULT NULL,
  `sort_order` int NOT NULL DEFAULT '0',
  `plant_count` int NOT NULL DEFAULT '0',
  `is_active` tinyint(1) NOT NULL DEFAULT '1',
  `created_at` datetime NOT NULL DEFAULT (now()),
  `updated_at` datetime NOT NULL DEFAULT (now()),
  PRIMARY KEY (`id`),
  UNIQUE KEY `name` (`name`),
  UNIQUE KEY `slug` (`slug`),
  KEY `idx_categories_parent_sort` (`parent_id`,`sort_order`),
  CONSTRAINT `plant_categories_ibfk_1` FOREIGN KEY (`parent_id`) REFERENCES `plant_categories` (`id`) ON DELETE RESTRICT
) ENGINE=InnoDB AUTO_INCREMENT=11 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci COMMENT='植物分类表';
/*!40101 SET character_set_client = @saved_cs_client */;
DROP TABLE IF EXISTS `plant_document_chunks`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `plant_document_chunks` (
  `id` bigint NOT NULL AUTO_INCREMENT,
  `plant_id` bigint NOT NULL,
  `category_id` bigint NOT NULL COMMENT '冗余分类ID',
  `chunk_index` int NOT NULL,
  `chunk_type` varchar(20) NOT NULL COMMENT 'general/care/disease/faq/safety',
  `content` text NOT NULL COMMENT '切片正文',
  `content_hash` char(64) NOT NULL COMMENT 'sha256',
  `char_count` int NOT NULL,
  `token_count` int DEFAULT NULL,
  `collection_name` varchar(64) NOT NULL,
  `vector_id` varchar(64) DEFAULT NULL COMMENT 'Chroma 文档主键',
  `embedding_model` varchar(64) NOT NULL,
  `embedding_dim` smallint NOT NULL,
  `metadata_json` json DEFAULT NULL,
  `sync_status` int NOT NULL DEFAULT '0' COMMENT '0待同步 1已同步 2失败',
  `synced_at` datetime DEFAULT NULL,
  `error_msg` varchar(500) DEFAULT NULL,
  `is_active` tinyint(1) NOT NULL DEFAULT '1',
  `created_at` datetime NOT NULL DEFAULT (now()),
  `updated_at` datetime NOT NULL DEFAULT (now()),
  PRIMARY KEY (`id`),
  UNIQUE KEY `uk_chunks_plant_index` (`plant_id`,`chunk_index`,`embedding_model`),
  UNIQUE KEY `uk_chunks_vector_id` (`vector_id`),
  KEY `idx_chunks_category_type` (`category_id`,`chunk_type`),
  KEY `idx_chunks_sync` (`sync_status`,`is_active`),
  KEY `idx_chunks_plant` (`plant_id`,`is_active`),
  CONSTRAINT `plant_document_chunks_ibfk_1` FOREIGN KEY (`plant_id`) REFERENCES `plants` (`id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci COMMENT='植物知识切片元数据表';
/*!40101 SET character_set_client = @saved_cs_client */;
DROP TABLE IF EXISTS `plant_parent_chunks`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `plant_parent_chunks` (
  `id` char(36) NOT NULL,
  `doc_name` varchar(255) NOT NULL COMMENT '手册文件名',
  `section_path` varchar(500) NOT NULL COMMENT '章节路径，如：第二章/病虫害防治',
  `content` text NOT NULL COMMENT '父块完整文本',
  `created_at` datetime NOT NULL DEFAULT (now()),
  PRIMARY KEY (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
/*!40101 SET character_set_client = @saved_cs_client */;
DROP TABLE IF EXISTS `plants`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `plants` (
  `id` bigint NOT NULL AUTO_INCREMENT,
  `category_id` bigint NOT NULL,
  `name` varchar(100) NOT NULL COMMENT '植物中文名',
  `alias` varchar(200) DEFAULT NULL COMMENT '别名，逗号分隔',
  `latin_name` varchar(150) DEFAULT NULL,
  `cover_image` varchar(500) NOT NULL COMMENT '封面图',
  `gallery` json DEFAULT NULL COMMENT '相册数组',
  `is_indoor` tinyint(1) NOT NULL DEFAULT '1' COMMENT '是否适合家养',
  `difficulty` int NOT NULL DEFAULT '1',
  `light_requirement` varchar(100) DEFAULT NULL,
  `water_requirement` varchar(100) DEFAULT NULL,
  `temperature_range` varchar(50) DEFAULT NULL,
  `humidity` varchar(50) DEFAULT NULL,
  `soil` varchar(150) DEFAULT NULL,
  `fertilizer` varchar(150) DEFAULT NULL,
  `toxicity` varchar(200) DEFAULT NULL,
  `air_purifying` tinyint(1) NOT NULL DEFAULT '0',
  `summary` varchar(255) DEFAULT NULL,
  `description` text COMMENT '详细介绍',
  `care_calendar` json DEFAULT NULL,
  `tags` json DEFAULT NULL,
  `view_count` int NOT NULL DEFAULT '0',
  `favorite_count` int NOT NULL DEFAULT '0',
  `status` int NOT NULL DEFAULT '1',
  `index_status` int NOT NULL DEFAULT '0' COMMENT '0未索引 1已索引 2失败',
  `created_at` datetime NOT NULL DEFAULT (now()),
  `updated_at` datetime NOT NULL DEFAULT (now()),
  PRIMARY KEY (`id`),
  KEY `idx_plants_name` (`name`),
  KEY `idx_plants_indoor` (`is_indoor`,`status`),
  KEY `idx_plants_category` (`category_id`,`status`,`id`),
  CONSTRAINT `plants_ibfk_1` FOREIGN KEY (`category_id`) REFERENCES `plant_categories` (`id`) ON DELETE RESTRICT
) ENGINE=InnoDB AUTO_INCREMENT=152 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci COMMENT='植物主表';
/*!40101 SET character_set_client = @saved_cs_client */;
DROP TABLE IF EXISTS `users`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `users` (
  `id` bigint NOT NULL AUTO_INCREMENT COMMENT '主键',
  `username` varchar(50) NOT NULL COMMENT '登录名',
  `email` varchar(120) DEFAULT NULL COMMENT '邮箱',
  `phone` varchar(20) DEFAULT NULL COMMENT '手机号',
  `hashed_password` varchar(255) NOT NULL COMMENT 'bcrypt 密码哈希',
  `nickname` varchar(50) DEFAULT NULL COMMENT '昵称',
  `avatar_url` varchar(500) DEFAULT NULL COMMENT '头像',
  `bio` varchar(200) DEFAULT NULL COMMENT '简介',
  `is_active` tinyint(1) NOT NULL DEFAULT '1' COMMENT '是否启用',
  `is_superuser` tinyint(1) NOT NULL DEFAULT '0' COMMENT '是否管理员',
  `last_login_at` datetime DEFAULT NULL,
  `status` int NOT NULL DEFAULT '1' COMMENT '1正常 0注销',
  `created_at` datetime NOT NULL DEFAULT (now()),
  `updated_at` datetime NOT NULL DEFAULT (now()),
  PRIMARY KEY (`id`),
  UNIQUE KEY `username` (`username`),
  UNIQUE KEY `email` (`email`),
  UNIQUE KEY `phone` (`phone`)
) ENGINE=InnoDB AUTO_INCREMENT=11 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci COMMENT='用户表';
/*!40101 SET character_set_client = @saved_cs_client */;
/*!40103 SET TIME_ZONE=@OLD_TIME_ZONE */;

/*!40101 SET SQL_MODE=@OLD_SQL_MODE */;
/*!40014 SET FOREIGN_KEY_CHECKS=@OLD_FOREIGN_KEY_CHECKS */;
/*!40014 SET UNIQUE_CHECKS=@OLD_UNIQUE_CHECKS */;
/*!40101 SET CHARACTER_SET_CLIENT=@OLD_CHARACTER_SET_CLIENT */;
/*!40101 SET CHARACTER_SET_RESULTS=@OLD_CHARACTER_SET_RESULTS */;
/*!40101 SET COLLATION_CONNECTION=@OLD_COLLATION_CONNECTION */;
/*!40111 SET SQL_NOTES=@OLD_SQL_NOTES */;


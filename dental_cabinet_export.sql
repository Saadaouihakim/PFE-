-- MySQL dump 10.13  Distrib 8.0.45, for Linux (x86_64)
--
-- Host: localhost    Database: dental_cabinet
-- ------------------------------------------------------
-- Server version	8.0.45-0ubuntu0.24.04.1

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

--
-- Table structure for table `appointments`
--

DROP TABLE IF EXISTS `appointments`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `appointments` (
  `id` bigint unsigned NOT NULL AUTO_INCREMENT,
  `patient_id` bigint unsigned DEFAULT NULL,
  `doctor_id` bigint unsigned DEFAULT NULL,
  `date` date NOT NULL,
  `time` time NOT NULL,
  `reason` varchar(255) COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `status` varchar(255) COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT 'planned',
  `description` text COLLATE utf8mb4_unicode_ci,
  `raw_patient_name` varchar(255) COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `raw_patient_email` varchar(255) COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `raw_patient_phone` varchar(255) COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `match_status` enum('matched','unmatched','manual') COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT 'unmatched',
  `google_event_id` varchar(255) COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `google_calendar_id` varchar(255) COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `synced_at` timestamp NULL DEFAULT NULL,
  `created_at` timestamp NULL DEFAULT NULL,
  `updated_at` timestamp NULL DEFAULT NULL,
  PRIMARY KEY (`id`),
  UNIQUE KEY `google_event_id` (`google_event_id`),
  KEY `patient_id` (`patient_id`),
  KEY `doctor_id` (`doctor_id`),
  CONSTRAINT `appointments_ibfk_1` FOREIGN KEY (`patient_id`) REFERENCES `patient` (`id`),
  CONSTRAINT `appointments_ibfk_2` FOREIGN KEY (`doctor_id`) REFERENCES `doctor` (`id`)
) ENGINE=InnoDB AUTO_INCREMENT=4 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `appointments`
--

LOCK TABLES `appointments` WRITE;
/*!40000 ALTER TABLE `appointments` DISABLE KEYS */;
INSERT INTO `appointments` VALUES (1,3,3,'2026-04-22','09:30:00','alignement dentaire','planned',NULL,'Saadaoui Abdelhakim',NULL,'','matched','a7savv0u25ckkku0sumjepofvg','000ce4e4b6a4b941622c857be4dc3705314765c46590f4a3f2564bd51b99a51c@group.calendar.google.com','2026-04-21 11:30:04','2026-04-21 11:30:04','2026-04-21 11:30:04'),(2,4,2,'2026-04-22','09:30:00','contrôle','planned',NULL,'Saadaoui Abdelhakim',NULL,'+33745718646','matched','leci3mt68sefmt5mj40p3iph7k','6ce168dfdb71b3af40ad19f405aa54742d5063ec62fb5001c71c455c725539a2@group.calendar.google.com','2026-04-21 11:32:06','2026-04-21 11:32:06','2026-04-21 11:32:06'),(3,5,1,'2026-04-22','09:30:00','urgence','planned',NULL,'Saadaoui Abdelaziz',NULL,'+33123455678','matched','kdk73hc8tqi05ssg44v1seg48o','1a81912d0a0525b6c5c937e20c10a51ea74b944fe6c1145789e27418e93d137f@group.calendar.google.com','2026-04-21 12:13:01','2026-04-21 12:13:01','2026-04-21 12:13:01');
/*!40000 ALTER TABLE `appointments` ENABLE KEYS */;
UNLOCK TABLES;

--
-- Table structure for table `disponibilite`
--

DROP TABLE IF EXISTS `disponibilite`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `disponibilite` (
  `id` bigint unsigned NOT NULL AUTO_INCREMENT,
  `doctor_id` bigint unsigned NOT NULL,
  `jour` enum('Lundi','Mardi','Mercredi','Jeudi','Vendredi','Samedi','Dimanche') COLLATE utf8mb4_unicode_ci NOT NULL,
  `heure_debut` time NOT NULL,
  `heure_fin` time NOT NULL,
  `created_at` timestamp NULL DEFAULT NULL,
  `updated_at` timestamp NULL DEFAULT NULL,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uq_doctor_jour` (`doctor_id`,`jour`),
  CONSTRAINT `disponibilite_ibfk_1` FOREIGN KEY (`doctor_id`) REFERENCES `doctor` (`id`)
) ENGINE=InnoDB AUTO_INCREMENT=21 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `disponibilite`
--

LOCK TABLES `disponibilite` WRITE;
/*!40000 ALTER TABLE `disponibilite` DISABLE KEYS */;
INSERT INTO `disponibilite` VALUES (1,1,'Lundi','09:00:00','18:00:00','2026-04-12 21:48:17','2026-04-12 21:48:17'),(2,1,'Mardi','09:00:00','18:00:00','2026-04-12 21:48:17','2026-04-12 21:48:17'),(3,1,'Mercredi','09:00:00','18:00:00','2026-04-12 21:48:17','2026-04-12 21:48:17'),(4,1,'Jeudi','09:00:00','18:00:00','2026-04-12 21:48:17','2026-04-12 21:48:17'),(5,1,'Vendredi','09:00:00','18:00:00','2026-04-12 21:48:17','2026-04-12 21:48:17'),(6,2,'Lundi','09:00:00','17:00:00','2026-04-12 21:48:17','2026-04-12 21:48:17'),(7,2,'Mardi','09:00:00','17:00:00','2026-04-12 21:48:17','2026-04-12 21:48:17'),(8,2,'Mercredi','09:00:00','17:00:00','2026-04-12 21:48:17','2026-04-12 21:48:17'),(9,2,'Jeudi','09:00:00','17:00:00','2026-04-12 21:48:17','2026-04-12 21:48:17'),(10,2,'Vendredi','09:00:00','17:00:00','2026-04-12 21:48:17','2026-04-12 21:48:17'),(11,3,'Lundi','09:00:00','18:00:00','2026-04-12 21:48:17','2026-04-12 21:48:17'),(12,3,'Mardi','09:00:00','18:00:00','2026-04-12 21:48:17','2026-04-12 21:48:17'),(13,3,'Mercredi','09:00:00','18:00:00','2026-04-12 21:48:17','2026-04-12 21:48:17'),(14,3,'Jeudi','09:00:00','18:00:00','2026-04-12 21:48:17','2026-04-12 21:48:17'),(15,3,'Vendredi','09:00:00','18:00:00','2026-04-12 21:48:17','2026-04-12 21:48:17'),(16,4,'Lundi','09:00:00','17:00:00','2026-04-12 21:55:28','2026-04-12 21:55:28'),(17,4,'Mardi','09:00:00','17:00:00','2026-04-12 21:55:28','2026-04-12 21:55:28'),(18,4,'Mercredi','09:00:00','17:00:00','2026-04-12 21:55:28','2026-04-12 21:55:28'),(19,4,'Jeudi','09:00:00','17:00:00','2026-04-12 21:55:28','2026-04-12 21:55:28'),(20,4,'Vendredi','09:00:00','17:00:00','2026-04-12 21:55:28','2026-04-12 21:55:28');
/*!40000 ALTER TABLE `disponibilite` ENABLE KEYS */;
UNLOCK TABLES;

--
-- Table structure for table `doctor`
--

DROP TABLE IF EXISTS `doctor`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `doctor` (
  `id` bigint unsigned NOT NULL AUTO_INCREMENT,
  `name` varchar(255) COLLATE utf8mb4_unicode_ci NOT NULL,
  `email` varchar(255) COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `phone` varchar(50) COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `specialty` varchar(255) COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `google_calendar_id` varchar(255) COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `created_at` timestamp NULL DEFAULT NULL,
  `updated_at` timestamp NULL DEFAULT NULL,
  PRIMARY KEY (`id`),
  UNIQUE KEY `email` (`email`)
) ENGINE=InnoDB AUTO_INCREMENT=5 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `doctor`
--

LOCK TABLES `doctor` WRITE;
/*!40000 ALTER TABLE `doctor` DISABLE KEYS */;
INSERT INTO `doctor` VALUES (1,'Dr Dupont','dupont@cabinet-dentaire.fr','','chirurgie, implantologie, parodontologie','1a81912d0a0525b6c5c937e20c10a51ea74b944fe6c1145789e27418e93d137f@group.calendar.google.com',NULL,'2026-04-12 21:47:56'),(2,'Dr Martin','martin@cabinet-dentaire.fr','','orthodontie, esthétique, blanchiment, facettes','6ce168dfdb71b3af40ad19f405aa54742d5063ec62fb5001c71c455c725539a2@group.calendar.google.com',NULL,'2026-04-12 21:47:56'),(3,'Dr Sebban','sebban@cabinet-dentaire.fr',NULL,'soins généraux, prothèse amovible, prothèse fixe, détartrage','000ce4e4b6a4b941622c857be4dc3705314765c46590f4a3f2564bd51b99a51c@group.calendar.google.com','2026-04-12 21:48:17','2026-04-12 21:48:17'),(4,'Dr Moreau','moreau@cabinet-dentaire.fr',NULL,'soins généraux, pédiatrie, urgences','6f55fb5e79155b08ba0981e0c128e64916e4dcec1f48d3cae812928c2c19d71e@group.calendar.google.com','2026-04-12 21:53:30','2026-04-12 21:53:30');
/*!40000 ALTER TABLE `doctor` ENABLE KEYS */;
UNLOCK TABLES;

--
-- Table structure for table `patient`
--

DROP TABLE IF EXISTS `patient`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `patient` (
  `id` bigint unsigned NOT NULL AUTO_INCREMENT,
  `name` varchar(255) COLLATE utf8mb4_unicode_ci NOT NULL,
  `email` varchar(255) COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `phone` varchar(50) COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `date_of_birth` date DEFAULT NULL,
  `created_at` timestamp NULL DEFAULT NULL,
  `updated_at` timestamp NULL DEFAULT NULL,
  PRIMARY KEY (`id`)
) ENGINE=InnoDB AUTO_INCREMENT=6 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `patient`
--

LOCK TABLES `patient` WRITE;
/*!40000 ALTER TABLE `patient` DISABLE KEYS */;
INSERT INTO `patient` VALUES (1,'Abdelhakim',NULL,'+33612345678',NULL,'2026-04-12 22:26:04','2026-04-12 22:26:04'),(2,'Saadaoui',NULL,'0612345678',NULL,'2026-04-12 22:37:50','2026-04-12 22:37:50'),(3,'Saadaoui Abdelhakim',NULL,NULL,NULL,'2026-04-21 11:30:02','2026-04-21 11:30:02'),(4,'Saadaoui Abdelhakim',NULL,'+33745718646',NULL,'2026-04-21 11:32:05','2026-04-21 11:32:05'),(5,'Saadaoui Abdelaziz',NULL,'+33123455678',NULL,'2026-04-21 12:12:59','2026-04-21 12:12:59');
/*!40000 ALTER TABLE `patient` ENABLE KEYS */;
UNLOCK TABLES;

--
-- Table structure for table `sync_log`
--

DROP TABLE IF EXISTS `sync_log`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `sync_log` (
  `id` bigint unsigned NOT NULL AUTO_INCREMENT,
  `action` varchar(255) COLLATE utf8mb4_unicode_ci NOT NULL,
  `appointment_id` bigint unsigned DEFAULT NULL,
  `google_event_id` varchar(255) COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `status` enum('success','error') COLLATE utf8mb4_unicode_ci NOT NULL,
  `message` text COLLATE utf8mb4_unicode_ci,
  `created_at` timestamp NULL DEFAULT NULL,
  PRIMARY KEY (`id`),
  KEY `appointment_id` (`appointment_id`),
  CONSTRAINT `sync_log_ibfk_1` FOREIGN KEY (`appointment_id`) REFERENCES `appointments` (`id`)
) ENGINE=InnoDB AUTO_INCREMENT=136 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `sync_log`
--

LOCK TABLES `sync_log` WRITE;
/*!40000 ALTER TABLE `sync_log` DISABLE KEYS */;
INSERT INTO `sync_log` VALUES (1,'sync_error',NULL,NULL,'error','Erreur sync Doctor A : invalid_grant: Invalid JWT: Token must be a short-lived token (60 minutes) and in a reasonable timeframe. Check your iat and exp values in the JWT claim.','2026-04-01 22:10:48'),(2,'sync_error',NULL,NULL,'error','Erreur sync Doctor B : invalid_grant: Invalid JWT: Token must be a short-lived token (60 minutes) and in a reasonable timeframe. Check your iat and exp values in the JWT claim.','2026-04-01 22:10:48'),(3,'sync_error',NULL,NULL,'error','Erreur sync Doctor A : request to https://www.googleapis.com/oauth2/v4/token failed, reason: Client network socket disconnected before secure TLS connection was established','2026-04-12 11:16:11'),(4,'sync_error',NULL,NULL,'error','Erreur sync Doctor B : request to https://www.googleapis.com/oauth2/v4/token failed, reason: Client network socket disconnected before secure TLS connection was established','2026-04-12 11:16:56'),(5,'sync_error',NULL,NULL,'error','Erreur sync Dr Sebban : Not Found','2026-04-12 21:48:18'),(6,'sync_error',NULL,NULL,'error','Erreur sync Dr Dupont : request to https://www.googleapis.com/oauth2/v4/token failed, reason: getaddrinfo EAI_AGAIN www.googleapis.com','2026-04-13 10:00:40'),(7,'sync_error',NULL,NULL,'error','Erreur sync Dr Dupont : request to https://www.googleapis.com/oauth2/v4/token failed, reason: getaddrinfo EAI_AGAIN www.googleapis.com','2026-04-13 10:00:40'),(8,'sync_error',NULL,NULL,'error','Erreur sync Dr Martin : request to https://www.googleapis.com/oauth2/v4/token failed, reason: getaddrinfo EAI_AGAIN www.googleapis.com','2026-04-13 10:01:20'),(9,'sync_error',NULL,NULL,'error','Erreur sync Dr Martin : request to https://www.googleapis.com/oauth2/v4/token failed, reason: getaddrinfo EAI_AGAIN www.googleapis.com','2026-04-13 10:01:20'),(10,'sync_error',NULL,NULL,'error','Erreur sync Dr Sebban : request to https://www.googleapis.com/oauth2/v4/token failed, reason: getaddrinfo EAI_AGAIN www.googleapis.com','2026-04-13 10:01:58'),(11,'sync_error',NULL,NULL,'error','Erreur sync Dr Sebban : request to https://www.googleapis.com/oauth2/v4/token failed, reason: getaddrinfo EAI_AGAIN www.googleapis.com','2026-04-13 10:01:58'),(12,'sync_error',NULL,NULL,'error','Erreur sync Dr Moreau : request to https://www.googleapis.com/oauth2/v4/token failed, reason: getaddrinfo EAI_AGAIN www.googleapis.com','2026-04-13 10:02:36'),(13,'sync_error',NULL,NULL,'error','Erreur sync Dr Moreau : request to https://www.googleapis.com/oauth2/v4/token failed, reason: getaddrinfo EAI_AGAIN www.googleapis.com','2026-04-13 10:02:36'),(14,'sync_error',NULL,NULL,'error','Erreur sync Dr Dupont : request to https://www.googleapis.com/oauth2/v4/token failed, reason: getaddrinfo EAI_AGAIN www.googleapis.com','2026-04-13 10:15:00'),(15,'sync_error',NULL,NULL,'error','Erreur sync Dr Dupont : request to https://www.googleapis.com/oauth2/v4/token failed, reason: getaddrinfo EAI_AGAIN www.googleapis.com','2026-04-13 10:15:01'),(16,'sync_error',NULL,NULL,'error','Erreur sync Dr Martin : request to https://www.googleapis.com/oauth2/v4/token failed, reason: getaddrinfo EAI_AGAIN www.googleapis.com','2026-04-13 10:15:01'),(17,'sync_error',NULL,NULL,'error','Erreur sync Dr Martin : request to https://www.googleapis.com/oauth2/v4/token failed, reason: getaddrinfo EAI_AGAIN www.googleapis.com','2026-04-13 10:15:01'),(18,'sync_error',NULL,NULL,'error','Erreur sync Dr Sebban : request to https://www.googleapis.com/oauth2/v4/token failed, reason: getaddrinfo EAI_AGAIN www.googleapis.com','2026-04-13 10:15:02'),(19,'sync_error',NULL,NULL,'error','Erreur sync Dr Sebban : request to https://www.googleapis.com/oauth2/v4/token failed, reason: getaddrinfo EAI_AGAIN www.googleapis.com','2026-04-13 10:15:02'),(20,'sync_error',NULL,NULL,'error','Erreur sync Dr Moreau : request to https://www.googleapis.com/oauth2/v4/token failed, reason: getaddrinfo EAI_AGAIN www.googleapis.com','2026-04-13 10:15:02'),(21,'sync_error',NULL,NULL,'error','Erreur sync Dr Moreau : request to https://www.googleapis.com/oauth2/v4/token failed, reason: getaddrinfo EAI_AGAIN www.googleapis.com','2026-04-13 10:15:03'),(22,'sync_error',NULL,NULL,'error','Erreur sync Dr Dupont : request to https://www.googleapis.com/oauth2/v4/token failed, reason: getaddrinfo EAI_AGAIN www.googleapis.com','2026-04-13 10:30:01'),(23,'sync_error',NULL,NULL,'error','Erreur sync Dr Martin : request to https://www.googleapis.com/oauth2/v4/token failed, reason: getaddrinfo EAI_AGAIN www.googleapis.com','2026-04-13 10:30:02'),(24,'sync_error',NULL,NULL,'error','Erreur sync Dr Sebban : request to https://www.googleapis.com/oauth2/v4/token failed, reason: getaddrinfo EAI_AGAIN www.googleapis.com','2026-04-13 10:30:02'),(25,'sync_error',NULL,NULL,'error','Erreur sync Dr Moreau : request to https://www.googleapis.com/oauth2/v4/token failed, reason: getaddrinfo EAI_AGAIN www.googleapis.com','2026-04-13 10:30:03'),(26,'sync_error',NULL,NULL,'error','Erreur sync Dr Dupont : request to https://www.googleapis.com/oauth2/v4/token failed, reason: getaddrinfo EAI_AGAIN www.googleapis.com','2026-04-13 10:45:01'),(27,'sync_error',NULL,NULL,'error','Erreur sync Dr Martin : request to https://www.googleapis.com/oauth2/v4/token failed, reason: getaddrinfo EAI_AGAIN www.googleapis.com','2026-04-13 10:45:01'),(28,'sync_error',NULL,NULL,'error','Erreur sync Dr Sebban : request to https://www.googleapis.com/oauth2/v4/token failed, reason: getaddrinfo EAI_AGAIN www.googleapis.com','2026-04-13 10:45:02'),(29,'sync_error',NULL,NULL,'error','Erreur sync Dr Moreau : request to https://www.googleapis.com/oauth2/v4/token failed, reason: getaddrinfo EAI_AGAIN www.googleapis.com','2026-04-13 10:45:03'),(30,'sync_error',NULL,NULL,'error','Erreur sync Dr Dupont : request to https://www.googleapis.com/oauth2/v4/token failed, reason: getaddrinfo EAI_AGAIN www.googleapis.com','2026-04-13 13:16:02'),(31,'sync_error',NULL,NULL,'error','Erreur sync Dr Dupont : request to https://www.googleapis.com/oauth2/v4/token failed, reason: getaddrinfo EAI_AGAIN www.googleapis.com','2026-04-13 17:30:13'),(32,'sync_error',NULL,NULL,'error','Erreur sync Dr Martin : request to https://www.googleapis.com/oauth2/v4/token failed, reason: getaddrinfo EAI_AGAIN www.googleapis.com','2026-04-13 17:30:14'),(33,'sync_error',NULL,NULL,'error','Erreur sync Dr Sebban : request to https://www.googleapis.com/oauth2/v4/token failed, reason: getaddrinfo EAI_AGAIN www.googleapis.com','2026-04-13 17:30:15'),(34,'sync_error',NULL,NULL,'error','Erreur sync Dr Moreau : request to https://www.googleapis.com/oauth2/v4/token failed, reason: getaddrinfo EAI_AGAIN www.googleapis.com','2026-04-13 17:30:15'),(35,'sync_error',NULL,NULL,'error','Erreur sync Dr Dupont : request to https://www.googleapis.com/oauth2/v4/token failed, reason: getaddrinfo EAI_AGAIN www.googleapis.com','2026-04-13 17:45:43'),(36,'sync_error',NULL,NULL,'error','Erreur sync Dr Martin : request to https://www.googleapis.com/oauth2/v4/token failed, reason: getaddrinfo EAI_AGAIN www.googleapis.com','2026-04-13 17:46:30'),(37,'sync_error',NULL,NULL,'error','Erreur sync Dr Sebban : request to https://www.googleapis.com/oauth2/v4/token failed, reason: getaddrinfo EAI_AGAIN www.googleapis.com','2026-04-13 17:47:17'),(38,'sync_error',NULL,NULL,'error','Erreur sync Dr Moreau : request to https://www.googleapis.com/oauth2/v4/token failed, reason: getaddrinfo EAI_AGAIN www.googleapis.com','2026-04-13 17:48:04'),(39,'sync_error',NULL,NULL,'error','Erreur sync Dr Dupont : request to https://www.googleapis.com/oauth2/v4/token failed, reason: read ECONNRESET','2026-04-15 10:45:02'),(40,'sync_error',NULL,NULL,'error','Erreur sync Dr Martin : request to https://www.googleapis.com/oauth2/v4/token failed, reason: read ECONNRESET','2026-04-15 10:45:04'),(41,'sync_error',NULL,NULL,'error','Erreur sync Dr Sebban : request to https://www.googleapis.com/oauth2/v4/token failed, reason: read ECONNRESET','2026-04-15 10:45:05'),(42,'sync_error',NULL,NULL,'error','Erreur sync Dr Moreau : request to https://www.googleapis.com/oauth2/v4/token failed, reason: read ECONNRESET','2026-04-15 10:45:06'),(43,'sync_error',NULL,NULL,'error','Erreur sync Dr Dupont : request to https://www.googleapis.com/oauth2/v4/token failed, reason: read ECONNRESET','2026-04-15 11:00:03'),(44,'sync_error',NULL,NULL,'error','Erreur sync Dr Martin : request to https://www.googleapis.com/oauth2/v4/token failed, reason: read ECONNRESET','2026-04-15 11:00:04'),(45,'sync_error',NULL,NULL,'error','Erreur sync Dr Sebban : request to https://www.googleapis.com/oauth2/v4/token failed, reason: read ECONNRESET','2026-04-15 11:00:05'),(46,'sync_error',NULL,NULL,'error','Erreur sync Dr Moreau : request to https://www.googleapis.com/oauth2/v4/token failed, reason: read ECONNRESET','2026-04-15 11:00:07'),(47,'sync_error',NULL,NULL,'error','Erreur sync Dr Dupont : request to https://www.googleapis.com/oauth2/v4/token failed, reason: getaddrinfo EAI_AGAIN www.googleapis.com','2026-04-15 11:30:38'),(48,'sync_error',NULL,NULL,'error','Erreur sync Dr Martin : request to https://www.googleapis.com/oauth2/v4/token failed, reason: getaddrinfo EAI_AGAIN www.googleapis.com','2026-04-15 11:31:16'),(49,'sync_error',NULL,NULL,'error','Erreur sync Dr Sebban : request to https://www.googleapis.com/oauth2/v4/token failed, reason: getaddrinfo EAI_AGAIN www.googleapis.com','2026-04-15 11:31:54'),(50,'sync_error',NULL,NULL,'error','Erreur sync Dr Moreau : request to https://www.googleapis.com/oauth2/v4/token failed, reason: getaddrinfo EAI_AGAIN www.googleapis.com','2026-04-15 11:32:31'),(51,'sync_error',NULL,NULL,'error','Erreur sync Dr Dupont : request to https://www.googleapis.com/oauth2/v4/token failed, reason: getaddrinfo EAI_AGAIN www.googleapis.com','2026-04-15 11:45:00'),(52,'sync_error',NULL,NULL,'error','Erreur sync Dr Martin : request to https://www.googleapis.com/oauth2/v4/token failed, reason: getaddrinfo EAI_AGAIN www.googleapis.com','2026-04-15 11:45:01'),(53,'sync_error',NULL,NULL,'error','Erreur sync Dr Sebban : request to https://www.googleapis.com/oauth2/v4/token failed, reason: getaddrinfo EAI_AGAIN www.googleapis.com','2026-04-15 11:45:02'),(54,'sync_error',NULL,NULL,'error','Erreur sync Dr Moreau : request to https://www.googleapis.com/oauth2/v4/token failed, reason: getaddrinfo EAI_AGAIN www.googleapis.com','2026-04-15 11:45:02'),(55,'sync_error',NULL,NULL,'error','Erreur sync Dr Dupont : request to https://www.googleapis.com/oauth2/v4/token failed, reason: Client network socket disconnected before secure TLS connection was established','2026-04-15 20:00:51'),(56,'sync_error',NULL,NULL,'error','Erreur sync Dr Dupont : request to https://www.googleapis.com/oauth2/v4/token failed, reason: getaddrinfo EAI_AGAIN www.googleapis.com','2026-04-15 20:15:39'),(57,'sync_error',NULL,NULL,'error','Erreur sync Dr Martin : request to https://www.googleapis.com/oauth2/v4/token failed, reason: getaddrinfo EAI_AGAIN www.googleapis.com','2026-04-15 20:16:17'),(58,'sync_error',NULL,NULL,'error','Erreur sync Dr Sebban : request to https://www.googleapis.com/oauth2/v4/token failed, reason: getaddrinfo EAI_AGAIN www.googleapis.com','2026-04-15 20:16:55'),(59,'sync_error',NULL,NULL,'error','Erreur sync Dr Moreau : request to https://www.googleapis.com/oauth2/v4/token failed, reason: getaddrinfo EAI_AGAIN www.googleapis.com','2026-04-15 20:17:33'),(60,'sync_error',NULL,NULL,'error','Erreur sync Dr Martin : request to https://www.googleapis.com/oauth2/v4/token failed, reason: getaddrinfo EAI_AGAIN www.googleapis.com','2026-04-15 20:22:15'),(61,'sync_error',NULL,NULL,'error','Erreur sync Dr Sebban : request to https://www.googleapis.com/oauth2/v4/token failed, reason: getaddrinfo EAI_AGAIN www.googleapis.com','2026-04-15 20:22:54'),(62,'sync_error',NULL,NULL,'error','Erreur sync Dr Moreau : request to https://www.googleapis.com/oauth2/v4/token failed, reason: getaddrinfo EAI_AGAIN www.googleapis.com','2026-04-15 20:23:33'),(63,'sync_error',NULL,NULL,'error','Erreur sync Dr Dupont : request to https://www.googleapis.com/oauth2/v4/token failed, reason: getaddrinfo EAI_AGAIN www.googleapis.com','2026-04-15 20:30:38'),(64,'sync_error',NULL,NULL,'error','Erreur sync Dr Martin : request to https://www.googleapis.com/oauth2/v4/token failed, reason: getaddrinfo EAI_AGAIN www.googleapis.com','2026-04-15 20:31:16'),(65,'sync_error',NULL,NULL,'error','Erreur sync Dr Sebban : request to https://www.googleapis.com/oauth2/v4/token failed, reason: getaddrinfo EAI_AGAIN www.googleapis.com','2026-04-15 20:31:54'),(66,'sync_error',NULL,NULL,'error','Erreur sync Dr Moreau : request to https://www.googleapis.com/oauth2/v4/token failed, reason: getaddrinfo EAI_AGAIN www.googleapis.com','2026-04-15 20:32:31'),(67,'sync_error',NULL,NULL,'error','Erreur sync Dr Dupont : request to https://www.googleapis.com/oauth2/v4/token failed, reason: getaddrinfo EAI_AGAIN www.googleapis.com','2026-04-15 20:45:40'),(68,'sync_error',NULL,NULL,'error','Erreur sync Dr Martin : request to https://www.googleapis.com/oauth2/v4/token failed, reason: getaddrinfo EAI_AGAIN www.googleapis.com','2026-04-15 20:46:20'),(69,'sync_error',NULL,NULL,'error','Erreur sync Dr Sebban : request to https://www.googleapis.com/oauth2/v4/token failed, reason: getaddrinfo EAI_AGAIN www.googleapis.com','2026-04-15 20:46:59'),(70,'sync_error',NULL,NULL,'error','Erreur sync Dr Moreau : request to https://www.googleapis.com/oauth2/v4/token failed, reason: getaddrinfo EAI_AGAIN www.googleapis.com','2026-04-15 20:47:37'),(71,'sync_error',NULL,NULL,'error','Erreur sync Dr Dupont : request to https://www.googleapis.com/oauth2/v4/token failed, reason: getaddrinfo EAI_AGAIN www.googleapis.com','2026-04-15 21:00:01'),(72,'sync_error',NULL,NULL,'error','Erreur sync Dr Martin : request to https://www.googleapis.com/oauth2/v4/token failed, reason: getaddrinfo EAI_AGAIN www.googleapis.com','2026-04-15 21:00:02'),(73,'sync_error',NULL,NULL,'error','Erreur sync Dr Sebban : request to https://www.googleapis.com/oauth2/v4/token failed, reason: getaddrinfo EAI_AGAIN www.googleapis.com','2026-04-15 21:00:02'),(74,'sync_error',NULL,NULL,'error','Erreur sync Dr Moreau : request to https://www.googleapis.com/oauth2/v4/token failed, reason: getaddrinfo EAI_AGAIN www.googleapis.com','2026-04-15 21:00:03'),(75,'sync_error',NULL,NULL,'error','Erreur sync Dr Dupont : request to https://www.googleapis.com/oauth2/v4/token failed, reason: getaddrinfo EAI_AGAIN www.googleapis.com','2026-04-16 11:15:40'),(76,'sync_error',NULL,NULL,'error','Erreur sync Dr Martin : request to https://www.googleapis.com/oauth2/v4/token failed, reason: getaddrinfo EAI_AGAIN www.googleapis.com','2026-04-16 11:16:19'),(77,'sync_error',NULL,NULL,'error','Erreur sync Dr Dupont : request to https://www.googleapis.com/oauth2/v4/token failed, reason: Client network socket disconnected before secure TLS connection was established','2026-04-16 23:45:50'),(78,'sync_error',NULL,NULL,'error','Erreur sync Dr Martin : request to https://www.googleapis.com/oauth2/v4/token failed, reason: Client network socket disconnected before secure TLS connection was established','2026-04-16 23:46:27'),(79,'sync_error',NULL,NULL,'error','Erreur sync Dr Dupont : request to https://www.googleapis.com/oauth2/v4/token failed, reason: getaddrinfo EAI_AGAIN www.googleapis.com','2026-04-17 10:15:37'),(80,'sync_error',NULL,NULL,'error','Erreur sync Dr Martin : request to https://www.googleapis.com/oauth2/v4/token failed, reason: getaddrinfo EAI_AGAIN www.googleapis.com','2026-04-17 10:16:14'),(81,'sync_error',NULL,NULL,'error','Erreur sync Dr Sebban : request to https://www.googleapis.com/oauth2/v4/token failed, reason: getaddrinfo EAI_AGAIN www.googleapis.com','2026-04-17 10:16:52'),(82,'sync_error',NULL,NULL,'error','Erreur sync Dr Moreau : request to https://www.googleapis.com/oauth2/v4/token failed, reason: getaddrinfo EAI_AGAIN www.googleapis.com','2026-04-17 10:17:29'),(83,'sync_error',NULL,NULL,'error','Erreur sync Dr Dupont : request to https://www.googleapis.com/oauth2/v4/token failed, reason: getaddrinfo EAI_AGAIN www.googleapis.com','2026-04-20 18:00:41'),(84,'sync_error',NULL,NULL,'error','Erreur sync Dr Martin : request to https://www.googleapis.com/oauth2/v4/token failed, reason: getaddrinfo EAI_AGAIN www.googleapis.com','2026-04-20 18:01:19'),(85,'sync_error',NULL,NULL,'error','Erreur sync Dr Sebban : request to https://www.googleapis.com/oauth2/v4/token failed, reason: getaddrinfo EAI_AGAIN www.googleapis.com','2026-04-20 18:01:57'),(86,'sync_error',NULL,NULL,'error','Erreur sync Dr Moreau : request to https://www.googleapis.com/oauth2/v4/token failed, reason: getaddrinfo EAI_AGAIN www.googleapis.com','2026-04-20 18:02:35'),(87,'sync_error',NULL,NULL,'error','Erreur sync Dr Dupont : request to https://www.googleapis.com/oauth2/v4/token failed, reason: getaddrinfo EAI_AGAIN www.googleapis.com','2026-04-20 18:15:39'),(88,'sync_error',NULL,NULL,'error','Erreur sync Dr Martin : request to https://www.googleapis.com/oauth2/v4/token failed, reason: getaddrinfo EAI_AGAIN www.googleapis.com','2026-04-20 18:16:17'),(89,'sync_error',NULL,NULL,'error','Erreur sync Dr Sebban : request to https://www.googleapis.com/oauth2/v4/token failed, reason: getaddrinfo EAI_AGAIN www.googleapis.com','2026-04-20 18:16:55'),(90,'sync_error',NULL,NULL,'error','Erreur sync Dr Moreau : request to https://www.googleapis.com/oauth2/v4/token failed, reason: getaddrinfo EAI_AGAIN www.googleapis.com','2026-04-20 18:17:33'),(91,'sync_error',NULL,NULL,'error','Erreur sync Dr Dupont : request to https://www.googleapis.com/oauth2/v4/token failed, reason: getaddrinfo EAI_AGAIN www.googleapis.com','2026-04-20 18:30:38'),(92,'sync_error',NULL,NULL,'error','Erreur sync Dr Martin : request to https://www.googleapis.com/oauth2/v4/token failed, reason: getaddrinfo EAI_AGAIN www.googleapis.com','2026-04-20 18:31:17'),(93,'sync_error',NULL,NULL,'error','Erreur sync Dr Sebban : request to https://www.googleapis.com/oauth2/v4/token failed, reason: getaddrinfo EAI_AGAIN www.googleapis.com','2026-04-20 18:31:55'),(94,'sync_error',NULL,NULL,'error','Erreur sync Dr Moreau : request to https://www.googleapis.com/oauth2/v4/token failed, reason: getaddrinfo EAI_AGAIN www.googleapis.com','2026-04-20 18:32:32'),(95,'sync_error',NULL,NULL,'error','Erreur sync Dr Dupont : request to https://www.googleapis.com/oauth2/v4/token failed, reason: getaddrinfo EAI_AGAIN www.googleapis.com','2026-04-20 18:45:38'),(96,'sync_error',NULL,NULL,'error','Erreur sync Dr Martin : request to https://www.googleapis.com/oauth2/v4/token failed, reason: getaddrinfo EAI_AGAIN www.googleapis.com','2026-04-20 18:46:15'),(97,'sync_error',NULL,NULL,'error','Erreur sync Dr Sebban : request to https://www.googleapis.com/oauth2/v4/token failed, reason: getaddrinfo EAI_AGAIN www.googleapis.com','2026-04-20 18:46:55'),(98,'sync_error',NULL,NULL,'error','Erreur sync Dr Moreau : request to https://www.googleapis.com/oauth2/v4/token failed, reason: getaddrinfo EAI_AGAIN www.googleapis.com','2026-04-20 18:47:33'),(99,'sync_error',NULL,NULL,'error','Erreur sync Dr Dupont : request to https://www.googleapis.com/oauth2/v4/token failed, reason: getaddrinfo EAI_AGAIN www.googleapis.com','2026-04-20 19:00:00'),(100,'sync_error',NULL,NULL,'error','Erreur sync Dr Martin : request to https://www.googleapis.com/oauth2/v4/token failed, reason: getaddrinfo EAI_AGAIN www.googleapis.com','2026-04-20 19:00:01'),(101,'sync_error',NULL,NULL,'error','Erreur sync Dr Sebban : request to https://www.googleapis.com/oauth2/v4/token failed, reason: getaddrinfo EAI_AGAIN www.googleapis.com','2026-04-20 19:00:02'),(102,'sync_error',NULL,NULL,'error','Erreur sync Dr Moreau : request to https://www.googleapis.com/oauth2/v4/token failed, reason: getaddrinfo EAI_AGAIN www.googleapis.com','2026-04-20 19:00:02'),(103,'sync_error',NULL,NULL,'error','Erreur sync Dr Dupont : request to https://www.googleapis.com/oauth2/v4/token failed, reason: getaddrinfo EAI_AGAIN www.googleapis.com','2026-04-20 19:15:01'),(104,'sync_error',NULL,NULL,'error','Erreur sync Dr Martin : request to https://www.googleapis.com/oauth2/v4/token failed, reason: getaddrinfo EAI_AGAIN www.googleapis.com','2026-04-20 19:15:01'),(105,'sync_error',NULL,NULL,'error','Erreur sync Dr Sebban : request to https://www.googleapis.com/oauth2/v4/token failed, reason: getaddrinfo EAI_AGAIN www.googleapis.com','2026-04-20 19:15:02'),(106,'sync_error',NULL,NULL,'error','Erreur sync Dr Moreau : request to https://www.googleapis.com/oauth2/v4/token failed, reason: getaddrinfo EAI_AGAIN www.googleapis.com','2026-04-20 19:15:03'),(107,'sync_error',NULL,NULL,'error','Erreur sync Dr Dupont : request to https://www.googleapis.com/oauth2/v4/token failed, reason: getaddrinfo EAI_AGAIN www.googleapis.com','2026-04-20 19:30:01'),(108,'sync_error',NULL,NULL,'error','Erreur sync Dr Martin : request to https://www.googleapis.com/oauth2/v4/token failed, reason: getaddrinfo EAI_AGAIN www.googleapis.com','2026-04-20 19:30:02'),(109,'sync_error',NULL,NULL,'error','Erreur sync Dr Sebban : request to https://www.googleapis.com/oauth2/v4/token failed, reason: getaddrinfo EAI_AGAIN www.googleapis.com','2026-04-20 19:30:02'),(110,'sync_error',NULL,NULL,'error','Erreur sync Dr Moreau : request to https://www.googleapis.com/oauth2/v4/token failed, reason: getaddrinfo EAI_AGAIN www.googleapis.com','2026-04-20 19:30:03'),(111,'sync_error',NULL,NULL,'error','Erreur sync Dr Dupont : request to https://www.googleapis.com/oauth2/v4/token failed, reason: getaddrinfo EAI_AGAIN www.googleapis.com','2026-04-20 22:30:00'),(112,'sync_error',NULL,NULL,'error','Erreur sync Dr Martin : request to https://www.googleapis.com/oauth2/v4/token failed, reason: getaddrinfo EAI_AGAIN www.googleapis.com','2026-04-20 22:30:01'),(113,'sync_error',NULL,NULL,'error','Erreur sync Dr Sebban : request to https://www.googleapis.com/oauth2/v4/token failed, reason: getaddrinfo EAI_AGAIN www.googleapis.com','2026-04-20 22:30:02'),(114,'sync_error',NULL,NULL,'error','Erreur sync Dr Moreau : request to https://www.googleapis.com/oauth2/v4/token failed, reason: getaddrinfo EAI_AGAIN www.googleapis.com','2026-04-20 22:30:03'),(115,'sync_error',NULL,NULL,'error','Erreur sync Dr Dupont : request to https://www.googleapis.com/oauth2/v4/token failed, reason: getaddrinfo EAI_AGAIN www.googleapis.com','2026-04-20 22:45:01'),(116,'sync_error',NULL,NULL,'error','Erreur sync Dr Martin : request to https://www.googleapis.com/oauth2/v4/token failed, reason: getaddrinfo EAI_AGAIN www.googleapis.com','2026-04-20 22:45:02'),(117,'sync_error',NULL,NULL,'error','Erreur sync Dr Sebban : request to https://www.googleapis.com/oauth2/v4/token failed, reason: getaddrinfo EAI_AGAIN www.googleapis.com','2026-04-20 22:45:02'),(118,'sync_error',NULL,NULL,'error','Erreur sync Dr Moreau : request to https://www.googleapis.com/oauth2/v4/token failed, reason: getaddrinfo EAI_AGAIN www.googleapis.com','2026-04-20 22:45:03'),(119,'sync_error',NULL,NULL,'error','Erreur sync Dr Dupont : request to https://www.googleapis.com/oauth2/v4/token failed, reason: getaddrinfo EAI_AGAIN www.googleapis.com','2026-04-20 23:00:00'),(120,'sync_error',NULL,NULL,'error','Erreur sync Dr Martin : request to https://www.googleapis.com/oauth2/v4/token failed, reason: getaddrinfo EAI_AGAIN www.googleapis.com','2026-04-20 23:00:01'),(121,'sync_error',NULL,NULL,'error','Erreur sync Dr Sebban : request to https://www.googleapis.com/oauth2/v4/token failed, reason: getaddrinfo EAI_AGAIN www.googleapis.com','2026-04-20 23:00:02'),(122,'sync_error',NULL,NULL,'error','Erreur sync Dr Moreau : request to https://www.googleapis.com/oauth2/v4/token failed, reason: getaddrinfo EAI_AGAIN www.googleapis.com','2026-04-20 23:00:03'),(123,'create_rdv',1,'a7savv0u25ckkku0sumjepofvg','success','RDV créé pour Saadaoui Abdelhakim le 2026-04-22 à 09:30:00 avec Dr Sebban','2026-04-21 11:30:04'),(124,'create_rdv',2,'leci3mt68sefmt5mj40p3iph7k','success','RDV créé pour Saadaoui Abdelhakim le 2026-04-22 à 09:30:00 avec Dr Martin','2026-04-21 11:32:06'),(125,'create_rdv',3,'kdk73hc8tqi05ssg44v1seg48o','success','RDV créé pour Saadaoui Abdelaziz le 2026-04-22 à 09:30:00 avec Dr Dupont','2026-04-21 12:13:01'),(126,'sync_error',NULL,NULL,'error','Erreur sync Dr Dupont : request to https://www.googleapis.com/oauth2/v4/token failed, reason: getaddrinfo EAI_AGAIN www.googleapis.com','2026-04-22 09:15:38'),(127,'sync_error',NULL,NULL,'error','Erreur sync Dr Martin : request to https://www.googleapis.com/oauth2/v4/token failed, reason: getaddrinfo EAI_AGAIN www.googleapis.com','2026-04-22 09:16:16'),(128,'sync_error',NULL,NULL,'error','Erreur sync Dr Sebban : request to https://www.googleapis.com/oauth2/v4/token failed, reason: getaddrinfo EAI_AGAIN www.googleapis.com','2026-04-22 09:16:55'),(129,'sync_error',NULL,NULL,'error','Erreur sync Dr Moreau : request to https://www.googleapis.com/oauth2/v4/token failed, reason: getaddrinfo EAI_AGAIN www.googleapis.com','2026-04-22 09:17:32'),(130,'sync_error',NULL,NULL,'error','Erreur sync Dr Dupont : request to https://www.googleapis.com/oauth2/v4/token failed, reason: getaddrinfo EAI_AGAIN www.googleapis.com','2026-04-22 09:30:38'),(131,'sync_error',NULL,NULL,'error','Erreur sync Dr Martin : request to https://www.googleapis.com/oauth2/v4/token failed, reason: getaddrinfo EAI_AGAIN www.googleapis.com','2026-04-22 09:31:15'),(132,'sync_error',NULL,NULL,'error','Erreur sync Dr Sebban : request to https://www.googleapis.com/oauth2/v4/token failed, reason: getaddrinfo EAI_AGAIN www.googleapis.com','2026-04-22 09:31:53'),(133,'sync_error',NULL,NULL,'error','Erreur sync Dr Moreau : request to https://www.googleapis.com/oauth2/v4/token failed, reason: getaddrinfo EAI_AGAIN www.googleapis.com','2026-04-22 09:32:31'),(134,'sync_error',NULL,NULL,'error','Erreur sync Dr Dupont : request to https://www.googleapis.com/oauth2/v4/token failed, reason: getaddrinfo EAI_AGAIN www.googleapis.com','2026-04-22 09:45:38'),(135,'sync_error',NULL,NULL,'error','Erreur sync Dr Martin : request to https://www.googleapis.com/oauth2/v4/token failed, reason: getaddrinfo EAI_AGAIN www.googleapis.com','2026-04-22 09:46:17');
/*!40000 ALTER TABLE `sync_log` ENABLE KEYS */;
UNLOCK TABLES;
/*!40103 SET TIME_ZONE=@OLD_TIME_ZONE */;

/*!40101 SET SQL_MODE=@OLD_SQL_MODE */;
/*!40014 SET FOREIGN_KEY_CHECKS=@OLD_FOREIGN_KEY_CHECKS */;
/*!40014 SET UNIQUE_CHECKS=@OLD_UNIQUE_CHECKS */;
/*!40101 SET CHARACTER_SET_CLIENT=@OLD_CHARACTER_SET_CLIENT */;
/*!40101 SET CHARACTER_SET_RESULTS=@OLD_CHARACTER_SET_RESULTS */;
/*!40101 SET COLLATION_CONNECTION=@OLD_COLLATION_CONNECTION */;
/*!40111 SET SQL_NOTES=@OLD_SQL_NOTES */;

-- Dump completed on 2026-04-22 12:44:36

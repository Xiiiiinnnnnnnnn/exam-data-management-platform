-- 1. Roles for access control
CREATE TABLE `roles`  (
  `RoleID` int NOT NULL AUTO_INCREMENT,
  `RoleName` varchar(50) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `Description` varchar(255) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NULL DEFAULT NULL,
  PRIMARY KEY (`RoleID`) USING BTREE,
  UNIQUE INDEX `RoleName`(`RoleName` ASC) USING BTREE
) ENGINE = InnoDB AUTO_INCREMENT = 4 CHARACTER SET = utf8mb4 COLLATE = utf8mb4_0900_ai_ci ROW_FORMAT = Dynamic;

-- 2. Users
CREATE TABLE `users`  (
  `UserID` int NOT NULL AUTO_INCREMENT,
  `Username` varchar(50) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `Password` varchar(255) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `RealName` varchar(50) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `Email` varchar(100) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NULL DEFAULT NULL,
  `RoleID` int NOT NULL,
  `IsActive` tinyint NOT NULL DEFAULT 1,
  `CreatedAt` datetime NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`UserID`) USING BTREE,
  UNIQUE INDEX `Username`(`Username` ASC) USING BTREE,
  INDEX `RoleID`(`RoleID` ASC) USING BTREE,
  CONSTRAINT `users_ibfk_1` FOREIGN KEY (`RoleID`) REFERENCES `roles` (`RoleID`) ON DELETE RESTRICT ON UPDATE RESTRICT

) ENGINE = InnoDB AUTO_INCREMENT = 6 CHARACTER SET = utf8mb4 COLLATE = utf8mb4_0900_ai_ci ROW_FORMAT = Dynamic;

-- 3. Questions
CREATE TABLE `questions`  (
  `QuestionID` int NOT NULL AUTO_INCREMENT,
  `QuestionText` text CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `QuestionType` int NOT NULL,
  `OptionA` varchar(255) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NULL DEFAULT NULL,
  `OptionB` varchar(255) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NULL DEFAULT NULL,
  `OptionC` varchar(255) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NULL DEFAULT NULL,
  `OptionD` varchar(255) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NULL DEFAULT NULL,
  `CorrectAnswer` varchar(255) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `Subject` varchar(100) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NULL DEFAULT NULL,
  `Difficulty` int NULL DEFAULT NULL,
  `CreatedBy` int NOT NULL,
  `CreatedAt` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `UpdatedAt` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`QuestionID`) USING BTREE,
  INDEX `CreatedBy`(`CreatedBy` ASC) USING BTREE,
  CONSTRAINT `questions_ibfk_1` FOREIGN KEY (`CreatedBy`) REFERENCES `users` (`UserID`) ON DELETE RESTRICT ON UPDATE RESTRICT
) ENGINE = InnoDB AUTO_INCREMENT = 4 CHARACTER SET = utf8mb4 COLLATE = utf8mb4_0900_ai_ci ROW_FORMAT = Dynamic;


-- 4. Exam papers

CREATE TABLE `exampapers`  (
  `PaperID` int NOT NULL AUTO_INCREMENT,
  `PaperName` varchar(200) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `Subject` varchar(100) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `TotalScore` decimal(5, 2) NOT NULL,
  `Duration` int NULL DEFAULT NULL,
  `CreatedBy` int NOT NULL,
  `IsActive` tinyint NOT NULL DEFAULT 1,
  `IsPublished` tinyint NOT NULL DEFAULT 0,
  `CreatedAt` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`PaperID`) USING BTREE,
  INDEX `CreatedBy`(`CreatedBy` ASC) USING BTREE,
  CONSTRAINT `exampapers_ibfk_1` FOREIGN KEY (`CreatedBy`) REFERENCES `users` (`UserID`) ON DELETE RESTRICT ON UPDATE RESTRICT
) ENGINE = InnoDB AUTO_INCREMENT = 2 CHARACTER SET = utf8mb4 COLLATE = utf8mb4_0900_ai_ci ROW_FORMAT = Dynamic;


-- 5. Exam paper question assignments

CREATE TABLE `paperquestions`  (
  `ID` int NOT NULL AUTO_INCREMENT,
  `PaperID` int NOT NULL,
  `QuestionID` int NOT NULL,
  `QuestionOrder` int NOT NULL,
  `AssignedScore` decimal(5, 2) NOT NULL,
  PRIMARY KEY (`ID`) USING BTREE,
  UNIQUE INDEX `UK_PaperQuestion`(`PaperID` ASC, `QuestionID` ASC) USING BTREE,
  UNIQUE INDEX `UK_PaperOrder`(`PaperID` ASC, `QuestionOrder` ASC) USING BTREE,
  INDEX `QuestionID`(`QuestionID` ASC) USING BTREE,
  CONSTRAINT `paperquestions_ibfk_1` FOREIGN KEY (`PaperID`) REFERENCES `exampapers` (`PaperID`) ON DELETE CASCADE ON UPDATE RESTRICT,
  CONSTRAINT `paperquestions_ibfk_2` FOREIGN KEY (`QuestionID`) REFERENCES `questions` (`QuestionID`) ON DELETE CASCADE ON UPDATE RESTRICT
) ENGINE = Inn

-- 6. Exam records and scores
CREATE TABLE `examrecords`  (
  `RecordID` int NOT NULL AUTO_INCREMENT,
  `PaperID` int NOT NULL,
  `UserID` int NOT NULL,
  `StartTime` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `EndTime` datetime NULL DEFAULT NULL,
  `Score` decimal(5, 2) NULL DEFAULT NULL,
  `IsSubmitted` tinyint NOT NULL DEFAULT 0,
  `SubmittedAt` datetime NULL DEFAULT NULL,
  PRIMARY KEY (`RecordID`) USING BTREE,
  UNIQUE INDEX `UK_PaperUser`(`PaperID` ASC, `UserID` ASC) USING BTREE,
  INDEX `UserID`(`UserID` ASC) USING BTREE,
  CONSTRAINT `examrecords_ibfk_1` FOREIGN KEY (`PaperID`) REFERENCES `exampapers` (`PaperID`) ON DELETE RESTRICT ON UPDATE RESTRICT,
  CONSTRAINT `examrecords_ibfk_2` FOREIGN KEY (`UserID`) REFERENCES `users` (`UserID`) ON DELETE RESTRICT ON UPDATE RESTRICT
) ENGINE = InnoDB AUTO_INCREMENT = 3 CHARACTER SET = utf8mb4 COLLATE = utf8mb4_0900_ai_ci ROW_FORMAT = Dynamic;

-- Synchronization conflicts

CREATE TABLE SyncConflicts (
    ConflictID INT AUTO_INCREMENT PRIMARY KEY,
    LogID INT NOT NULL,                  -- Corresponding DataChangeLog ID
    TableName VARCHAR(100) NOT NULL,     -- Table where the conflict occurred
    RecordID VARCHAR(100) NOT NULL,      -- Primary key of the conflicting record
    SourceDB VARCHAR(50),                -- Source database identifier
    TargetDB VARCHAR(50),                -- Target database identifier
    SourceData JSON,                     -- Source row snapshot
    TargetData JSON,                     -- Conflicting row in the target database
    ConflictType VARCHAR(255),           -- Description of the conflict type
    Status INT DEFAULT 0,                -- Status 0 is pending and 1 is resolved.
    CreateTime DATETIME DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
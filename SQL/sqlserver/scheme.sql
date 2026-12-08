USE ExamSystemDB;
GO

-- 1. Roles for access control
CREATE TABLE Roles (
    RoleID INT IDENTITY(1,1) PRIMARY KEY,
    RoleName NVARCHAR(50) NOT NULL UNIQUE, -- Admin, Teacher, Student
    Description NVARCHAR(255)
);
GO

-- 2. Users
CREATE TABLE Users (
    UserID INT IDENTITY(1,1) PRIMARY KEY,  -- Start the identity sequence at 1.
    Username NVARCHAR(50) NOT NULL UNIQUE,
    Password NVARCHAR(255) NOT NULL,
    RealName NVARCHAR(50) NOT NULL,
    Email NVARCHAR(100),
    RoleID INT NOT NULL FOREIGN KEY REFERENCES Roles(RoleID),
    IsActive BIT NOT NULL DEFAULT 1, -- 1 is active and 0 is disabled.
    CreatedAt DATETIME2 DEFAULT GETDATE()
);
GO

-- 3. Questions
CREATE TABLE Questions (
    QuestionID INT IDENTITY(1,1) PRIMARY KEY,
    QuestionText NVARCHAR(MAX) NOT NULL, -- Question prompt
    QuestionType INT NOT NULL, -- 1 = single choice, 2 = multiple choice, 3 = true/false, 4 = short answer.
    OptionA NVARCHAR(255),
    OptionB NVARCHAR(255),
    OptionC NVARCHAR(255),
    OptionD NVARCHAR(255),
    CorrectAnswer NVARCHAR(255) NOT NULL,  -- Store the answer according to the question type.
    Subject NVARCHAR(100),-- Subject area
    Difficulty INT, -- Difficulty on a 1-5 scale
    CreatedBy INT NOT NULL FOREIGN KEY REFERENCES Users(UserID),
    CreatedAt DATETIME2 NOT NULL DEFAULT GETDATE(),
    UpdatedAt DATETIME2 NOT NULL DEFAULT GETDATE()
);
GO

-- 4. Exam papers
CREATE TABLE ExamPapers (
    PaperID INT IDENTITY(1,1) PRIMARY KEY,
    PaperName NVARCHAR(200) NOT NULL,
    Subject NVARCHAR(100) NOT NULL,
    TotalScore DECIMAL(5,2) NOT NULL,
    Duration INT, -- Exam duration in minutes
    CreatedBy INT NOT NULL FOREIGN KEY REFERENCES Users(UserID),
    IsActive BIT NOT NULL DEFAULT 1,
    IsPublished BIT NOT NULL DEFAULT 0, -- 1 is published and 0 is unpublished.
    CreatedAt DATETIME2 NOT NULL DEFAULT GETDATE()
);
GO

-- 5. Exam paper question assignments
CREATE TABLE PaperQuestions (
    ID INT IDENTITY(1,1) PRIMARY KEY,
    PaperID INT NOT NULL FOREIGN KEY REFERENCES ExamPapers(PaperID) ON DELETE CASCADE, -- Deleting an exam paper removes its question assignments.
    QuestionID INT NOT NULL FOREIGN KEY REFERENCES Questions(QuestionID) ON DELETE CASCADE,-- Deleting a question removes its exam paper assignments.
    QuestionOrder INT NOT NULL,
    AssignedScore DECIMAL(5,2) NOT NULL, -- Points assigned to this question
    UNIQUE (PaperID, QuestionOrder),
    UNIQUE (PaperID, QuestionID) -- Prevent duplicate question assignments within an exam paper.
);
GO

-- 6. Exam records and scores
CREATE TABLE ExamRecords (
    RecordID INT IDENTITY(1,1) PRIMARY KEY,
    PaperID INT NOT NULL FOREIGN KEY REFERENCES ExamPapers(PaperID),
    UserID INT NOT NULL FOREIGN KEY REFERENCES Users(UserID),
    StartTime DATETIME2 NOT NULL DEFAULT GETDATE(),
    EndTime DATETIME2,
    Score DECIMAL(5,2),
    IsSubmitted BIT NOT NULL DEFAULT 0,
    SubmittedAt DATETIME2,
    UNIQUE (PaperID, UserID) -- Allow one exam record per paper and user.
);
GO


CREATE TABLE SyncConflicts (
    ConflictID INT IDENTITY(1,1) PRIMARY KEY,
    LogID INT NOT NULL,
    TableName NVARCHAR(100) NOT NULL,
    RecordID NVARCHAR(100) NOT NULL,
    SourceDB NVARCHAR(50),
    TargetDB NVARCHAR(50),
    SourceData NVARCHAR(MAX),            -- Store JSON as a string in SQL Server.
    TargetData NVARCHAR(MAX),
    ConflictType NVARCHAR(255),
    Status INT DEFAULT 0,                -- Status 0 is pending and 1 is resolved.
    CreateTime DATETIME DEFAULT GETDATE()
);

-- Optional SQL Server constraint to validate JSON.
ALTER TABLE SyncConflicts ADD CONSTRAINT [CK_SyncConflicts_SourceData_JSON]
CHECK (ISJSON(SourceData) > 0);
ALTER TABLE SyncConflicts ADD CONSTRAINT [CK_SyncConflicts_TargetData_JSON]
CHECK (ISJSON(TargetData) > 0);
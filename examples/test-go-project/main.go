package main

import (
	"github.com/gin-gonic/gin"
)

func main() {
	r := gin.Default()

	// Public endpoints
	r.GET("/health", GetHealth)
	r.GET("/ping", Ping)

	// API v1 group
	v1 := r.Group("/api/v1")
	{
		// Users endpoints
		v1.GET("/users", GetUsers)
		v1.GET("/users/:id", GetUser)
		v1.POST("/users", CreateUser)
		v1.PUT("/users/:id", UpdateUser)
		v1.DELETE("/users/:id", DeleteUser)

		// Posts endpoints
		v1.GET("/posts", GetPosts)
		v1.POST("/posts", CreatePost)
	}

	r.Run(":8080")
}

func GetHealth(c *gin.Context) {
	c.JSON(200, gin.H{"status": "ok"})
}

func Ping(c *gin.Context) {
	c.JSON(200, gin.H{"message": "pong"})
}

func GetUsers(c *gin.Context) {
	page := c.Query("page")
	c.JSON(200, gin.H{"users": []string{}, "page": page})
}

func GetUser(c *gin.Context) {
	id := c.Param("id")
	c.JSON(200, gin.H{"user": gin.H{"id": id}})
}

func CreateUser(c *gin.Context) {
	c.JSON(201, gin.H{"message": "user created"})
}

func UpdateUser(c *gin.Context) {
	id := c.Param("id")
	c.JSON(200, gin.H{"message": "user updated", "id": id})
}

func DeleteUser(c *gin.Context) {
	id := c.Param("id")
	c.JSON(200, gin.H{"message": "user deleted", "id": id})
}

func GetPosts(c *gin.Context) {
	c.JSON(200, gin.H{"posts": []string{}})
}

func CreatePost(c *gin.Context) {
	c.JSON(201, gin.H{"message": "post created"})
}

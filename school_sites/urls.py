from django.urls import path
from . import views
app_name="school_sites"
urlpatterns=[
 path("<slug:slug>/studio/design/",views.design_settings,name="design"),
 path("<slug:slug>/studio/pages/<int:page_id>/builder/",views.page_builder,name="page_builder"),
 path("<slug:slug>/studio/pages/<int:page_id>/blocks/new/",views.edit_block,name="new_block"),
 path("<slug:slug>/studio/pages/<int:page_id>/blocks/<int:block_id>/",views.edit_block,name="edit_block"),
 path("<slug:slug>/studio/pages/<int:page_id>/blocks/<int:block_id>/delete/",views.delete_block,name="delete_block"),
 path("",views.directory,name="directory"),
 path("create/",views.create_school,name="create"),
 path("<slug:slug>/studio/",views.studio,name="studio"),
 path("<slug:slug>/studio/edit/",views.edit_school,name="edit_school"),
 path("<slug:slug>/studio/pages/new/",views.edit_page,name="new_page"),
 path("<slug:slug>/studio/pages/<int:page_id>/",views.edit_page,name="edit_page"),
 path("<slug:slug>/studio/announcements/new/",views.add_announcement,name="new_announcement"),
 path("<slug:slug>/studio/app/",views.app_settings,name="app_settings"),
 path("<slug:slug>/manifest.webmanifest",views.manifest,name="manifest"),
 path("<slug:slug>/sw.js",views.service_worker,name="service_worker"),
 path("<slug:slug>/pages/<slug:page_slug>/",views.public_page,name="page"),
 path("<slug:slug>/",views.public_home,name="home"),
]

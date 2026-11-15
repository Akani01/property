import json
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.http import Http404, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_http_methods
from .forms import SchoolForm, PageForm, AnnouncementForm, AppForm, DesignForm, BlockForm
from .models import School, Membership, SchoolPage, Announcement, SchoolAppSettings, SchoolDomain, SchoolDesign, PageBlock
from .opportunities import opportunity_context


def current_school(request, slug=None):
    domain = getattr(request,"school_site_domain",None)
    if domain:
        if slug and slug != domain.school.slug: raise Http404
        return domain.school
    if not slug: raise Http404
    return get_object_or_404(School,slug=slug)

def can_manage(user,school,roles=("owner","admin","editor")):
    return user.is_authenticated and Membership.objects.filter(school=school,user=user,role__in=roles).exists()

def require_manager(request,school,roles=("owner","admin","editor")):
    if not can_manage(request.user,school,roles): raise PermissionDenied

def directory(request):
    return render(request,"school_sites/directory.html",{"schools":School.objects.filter(published=True,verified=True).order_by("name")})

@login_required
def create_school(request):
    form=SchoolForm(request.POST or None,request.FILES or None)
    if request.method=="POST" and form.is_valid():
        with transaction.atomic():
            school=form.save(commit=False);school.owner=request.user;school.save()
            Membership.objects.create(school=school,user=request.user,role="owner")
            SchoolAppSettings.objects.create(school=school,app_name=school.name,short_name=school.name[:30])
        return redirect("school_sites:studio",slug=school.slug)
    return render(request,"school_sites/form.html",{"form":form,"heading":"Register a school"})

def public_home(request,slug=None):
    school=current_school(request,slug)
    if not school.published and not can_manage(request.user,school): raise Http404
    return render(request,"school_sites/home.html",{"school":school,"announcements":school.announcements.filter(published=True).order_by("-created_at")[:12],"pages":school.pages.filter(published=True), **opportunity_context(school)})

def public_page(request,slug,page_slug):
    school=current_school(request,slug)
    if not school.published and not can_manage(request.user,school): raise Http404
    page=get_object_or_404(SchoolPage,school=school,slug=page_slug,published=True)
    return render(request,"school_sites/page.html",{"school":school,"page":page, **opportunity_context(school)})

@login_required
def studio(request,slug):
    school=current_school(request,slug);require_manager(request,school)
    return render(request,"school_sites/studio.html",{"school":school,"pages":school.pages.order_by("title"),"announcements":school.announcements.order_by("-created_at")[:20],"domains":school.domains.all(),"design":SchoolDesign.objects.filter(school=school).first()})

@login_required
@require_http_methods(["GET","POST"])
def edit_school(request,slug):
    school=current_school(request,slug);require_manager(request,school,("owner","admin"))
    form=SchoolForm(request.POST or None,request.FILES or None,instance=school)
    if request.method=="POST" and form.is_valid():
        form.save();return redirect("school_sites:studio",slug=slug)
    return render(request,"school_sites/form.html",{"form":form,"heading":"Edit school"})

@login_required
@require_http_methods(["GET","POST"])
def edit_page(request,slug,page_id=None):
    school=current_school(request,slug);require_manager(request,school)
    page=get_object_or_404(SchoolPage,pk=page_id,school=school) if page_id else None
    form=PageForm(request.POST or None,instance=page)
    if request.method=="POST" and form.is_valid():
        obj=form.save(commit=False);obj.school=school;obj.save()
        return redirect("school_sites:studio",slug=slug)
    return render(request,"school_sites/form.html",{"form":form,"heading":"Edit page" if page else "New page"})

@login_required
@require_http_methods(["GET","POST"])
def add_announcement(request,slug):
    school=current_school(request,slug);require_manager(request,school)
    form=AnnouncementForm(request.POST or None)
    if request.method=="POST" and form.is_valid():
        obj=form.save(commit=False);obj.school=school;obj.save()
        return redirect("school_sites:studio",slug=slug)
    return render(request,"school_sites/form.html",{"form":form,"heading":"New announcement"})

@login_required
@require_http_methods(["GET","POST"])
def app_settings(request,slug):
    school=current_school(request,slug);require_manager(request,school,("owner","admin"))
    obj,_=SchoolAppSettings.objects.get_or_create(school=school,defaults={"app_name":school.name,"short_name":school.name[:30]})
    form=AppForm(request.POST or None,request.FILES or None,instance=obj)
    if request.method=="POST" and form.is_valid():
        form.save();return redirect("school_sites:studio",slug=slug)
    return render(request,"school_sites/form.html",{"form":form,"heading":"App builder settings"})

def manifest(request,slug=None):
    school=current_school(request,slug)
    if not school.published: raise Http404
    app=getattr(school,"app_settings",None)
    if not app or not app.enabled: raise Http404
    custom=bool(getattr(request,"school_site_domain",None))
    base="/" if custom else f"/schools/{school.slug}/"
    icons=[]
    if app.icon_192: icons.append({"src":app.icon_192.url,"sizes":"192x192","type":"image/png","purpose":"any maskable"})
    if app.icon_512: icons.append({"src":app.icon_512.url,"sizes":"512x512","type":"image/png","purpose":"any maskable"})
    result={"id":base,"name":app.app_name,"short_name":app.short_name,"start_url":base,"scope":base,"display":"standalone","background_color":"#ffffff","theme_color":school.theme_color,"icons":icons}
    response=JsonResponse(result,content_type="application/manifest+json")
    response["Cache-Control"]="no-cache"
    return response

def service_worker(request,slug=None):
    school=current_school(request,slug)
    if not school.published: raise Http404
    custom=bool(getattr(request,"school_site_domain",None))
    base="/" if custom else f"/schools/{school.slug}/"
    # Network-only by default: avoids caching private school/student data.
    script="self.addEventListener('install',e=>self.skipWaiting());self.addEventListener('activate',e=>e.waitUntil(self.clients.claim()));"
    response=HttpResponse(script,content_type="application/javascript")
    response["Service-Worker-Allowed"]=base
    response["Cache-Control"]="no-cache"
    return response


@login_required
@require_http_methods(["GET", "POST"])
def design_settings(request, slug):
    school = current_school(request, slug)
    require_manager(request, school, ("owner", "admin"))
    design, _ = SchoolDesign.objects.get_or_create(school=school)
    form = DesignForm(request.POST or None, instance=design)
    if request.method == "POST" and form.is_valid():
        form.save()
        return redirect("school_sites:studio", slug=slug)
    return render(request, "school_sites/form.html", {"form":form,"heading":"Design and OppoGlobe content"})

@login_required
@require_http_methods(["GET", "POST"])
def edit_block(request, slug, page_id, block_id=None):
    school = current_school(request, slug)
    require_manager(request, school)
    page = get_object_or_404(SchoolPage, school=school, pk=page_id)
    block = get_object_or_404(PageBlock, page=page, pk=block_id) if block_id else None
    form = BlockForm(request.POST or None, instance=block)
    if request.method == "POST" and form.is_valid():
        obj = form.save(commit=False)
        obj.page = page
        obj.save()
        return redirect("school_sites:page_builder", slug=slug, page_id=page.pk)
    return render(request, "school_sites/form.html", {"form":form,"heading":"Edit website block"})

@login_required
def page_builder(request, slug, page_id):
    school = current_school(request, slug)
    require_manager(request, school)
    page = get_object_or_404(SchoolPage, school=school, pk=page_id)
    return render(request, "school_sites/builder.html", {"school":school,"page":page})

@login_required
@require_http_methods(["POST"])
def delete_block(request, slug, page_id, block_id):
    school = current_school(request, slug)
    require_manager(request, school)
    page = get_object_or_404(SchoolPage, school=school, pk=page_id)
    get_object_or_404(PageBlock, page=page, pk=block_id).delete()
    return redirect("school_sites:page_builder", slug=slug, page_id=page_id)
